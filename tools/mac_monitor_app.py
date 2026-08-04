#!/usr/bin/env python3
"""macOS menu bar app for the ESP32 monitor data bridge."""

from __future__ import annotations

import json
import logging
import logging.handlers
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Optional

import rumps
from AppKit import (
    NSApplication,
    NSBackingStoreBuffered,
    NSButton,
    NSColor,
    NSControlStateValueOff,
    NSControlStateValueOn,
    NSFont,
    NSFontWeightSemibold,
    NSImage,
    NSImageSymbolConfiguration,
    NSMakeRect,
    NSPopUpButton,
    NSTextField,
    NSWindow,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskTitled,
    NSWorkspace,
)
from Foundation import NSObject, NSURL

from mac_monitor_bridge import (
    CodexMonitor,
    MacCpuSampler,
    SerialWriter,
    default_codex_database,
    memory_used_gb,
    serial_candidates,
    swap_used_gb,
)


APP_NAME = "ESP32 Monitor"
APP_SUPPORT = Path.home() / "Library" / "Application Support" / APP_NAME
CONFIG_PATH = APP_SUPPORT / "config.json"
LOG_DIR = Path.home() / "Library" / "Logs" / APP_NAME
LOG_PATH = LOG_DIR / "bridge.log"
SAMPLE_INTERVAL = 1.0


def configure_logging() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("esp32-monitor")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.handlers.RotatingFileHandler(
            LOG_PATH, maxBytes=512 * 1024, backupCount=2, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger


LOGGER = configure_logging()


def application_should_handle_reopen(delegate, _application, _visible_windows):
    callback = delegate._app.get("_reopen_callback")
    if callback is not None:
        callback()
    return True


rumps.rumps.NSApp.applicationShouldHandleReopen_hasVisibleWindows_ = (
    application_should_handle_reopen
)


def load_config() -> dict:
    defaults = {"running": True, "port": None}
    try:
        value = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return defaults
    if not isinstance(value, dict):
        return defaults
    return {
        "running": bool(value.get("running", True)),
        "port": value.get("port") if isinstance(value.get("port"), str) else None,
    }


def save_config(config: dict) -> None:
    APP_SUPPORT.mkdir(parents=True, exist_ok=True)
    temporary = CONFIG_PATH.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(config, ensure_ascii=True, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(CONFIG_PATH)


class BridgeWorker(threading.Thread):
    def __init__(self, generation: int, port: Optional[str], events: queue.Queue) -> None:
        super().__init__(name="esp32-monitor-bridge", daemon=True)
        self.generation = generation
        self.port = port
        self.events = events
        self.stop_event = threading.Event()
        self.serial: Optional[SerialWriter] = None
        self.last_state = ""

    def publish(self, kind: str, **payload) -> None:
        event = {"generation": self.generation, "kind": kind, **payload}
        try:
            self.events.put_nowait(event)
        except queue.Full:
            try:
                self.events.get_nowait()
            except queue.Empty:
                pass
            self.events.put_nowait(event)

    def publish_state(self, state: str) -> None:
        if state != self.last_state:
            self.last_state = state
            self.publish("state", value=state)
            LOGGER.info(state)

    def stop(self) -> None:
        self.stop_event.set()
        if self.serial is not None:
            self.serial.close()

    def run(self) -> None:
        try:
            cpu = MacCpuSampler("e-first")
            codex = CodexMonitor(default_codex_database(), None)
            self.serial = SerialWriter(self.port, 115200)
            self.publish_state("Starting")
            if self.stop_event.wait(0.25):
                return

            while not self.stop_event.is_set():
                cycle_started = time.monotonic()
                try:
                    p_core, e_core = cpu.sample()
                    status, task, stage, elapsed = codex.sample()
                    packet = {
                        "p": p_core,
                        "e": e_core,
                        "mem_gb": memory_used_gb(),
                        "swap_gb": swap_used_gb(),
                        "status": status,
                        "task": task,
                        "stage": stage,
                        "elapsed": elapsed,
                    }
                    self.publish("sample", packet=packet)
                    try:
                        self.serial.write(packet)
                    except (ConnectionError, FileNotFoundError) as error:
                        target = Path(self.port).name if self.port else "ESP32 serial port"
                        self.publish_state(f"Waiting for {target}")
                        LOGGER.debug("Serial unavailable: %s", error)
                    else:
                        connected = self.serial.connected_port or self.port or "serial port"
                        self.publish_state(f"Connected to {Path(connected).name}")
                except Exception as error:
                    LOGGER.exception("Collector cycle failed")
                    self.publish_state(f"Collector error: {type(error).__name__}")

                delay = max(0.0, SAMPLE_INTERVAL - (time.monotonic() - cycle_started))
                self.stop_event.wait(delay)
        except Exception as error:
            LOGGER.exception("Bridge failed to start")
            self.publish_state(f"Startup error: {type(error).__name__}")
        finally:
            if self.serial is not None:
                self.serial.close()
            self.publish("stopped")


class StatusWindowActions(NSObject):
    def initWithOwner_(self, owner):
        self = self.init()
        if self is not None:
            self.owner = owner
        return self

    def toggleBridge_(self, _sender) -> None:
        self.owner.toggle_bridge(None)

    def refreshPorts_(self, _sender) -> None:
        self.owner.refresh_ports()

    def selectPort_(self, sender) -> None:
        self.owner.select_port_value(self.owner.status_window.ports[sender.indexOfSelectedItem()])

    def toggleLogin_(self, _sender) -> None:
        self.owner.toggle_login(None)

    def openLog_(self, _sender) -> None:
        self.owner.open_log(None)


class StatusWindow:
    def __init__(self, owner) -> None:
        self.owner = owner
        self.actions = StatusWindowActions.alloc().initWithOwner_(owner)
        self.ports: list[Optional[str]] = []

        style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
        self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 440, 270), style, NSBackingStoreBuffered, False
        )
        self.window.setTitle_(APP_NAME)
        self.window.setReleasedWhenClosed_(False)
        self.window.center()
        content = self.window.contentView()

        self.status_label = NSTextField.labelWithString_("Stopped")
        self.status_label.setFrame_(NSMakeRect(20, 220, 400, 28))
        self.status_label.setFont_(NSFont.systemFontOfSize_weight_(17, NSFontWeightSemibold))
        content.addSubview_(self.status_label)

        self.metrics_label = NSTextField.labelWithString_("P --%   E --%   MEM --.- GB")
        self.metrics_label.setFrame_(NSMakeRect(20, 188, 400, 24))
        self.metrics_label.setTextColor_(NSColor.secondaryLabelColor())
        content.addSubview_(self.metrics_label)

        port_label = NSTextField.labelWithString_("Serial Port")
        port_label.setFrame_(NSMakeRect(20, 143, 90, 24))
        content.addSubview_(port_label)

        self.port_popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(
            NSMakeRect(110, 138, 310, 30), False
        )
        self.port_popup.setTarget_(self.actions)
        self.port_popup.setAction_("selectPort:")
        content.addSubview_(self.port_popup)

        self.bridge_button = NSButton.buttonWithTitle_target_action_(
            "Start Bridge", self.actions, "toggleBridge:"
        )
        self.bridge_button.setFrame_(NSMakeRect(20, 82, 125, 32))
        content.addSubview_(self.bridge_button)

        refresh_button = NSButton.buttonWithTitle_target_action_(
            "Refresh Ports", self.actions, "refreshPorts:"
        )
        refresh_button.setFrame_(NSMakeRect(155, 82, 125, 32))
        content.addSubview_(refresh_button)

        log_button = NSButton.buttonWithTitle_target_action_(
            "Open Log", self.actions, "openLog:"
        )
        log_button.setFrame_(NSMakeRect(290, 82, 130, 32))
        content.addSubview_(log_button)

        self.login_checkbox = NSButton.checkboxWithTitle_target_action_(
            "Launch at Login", self.actions, "toggleLogin:"
        )
        self.login_checkbox.setFrame_(NSMakeRect(20, 35, 200, 28))
        content.addSubview_(self.login_checkbox)

    def show(self) -> None:
        self.window.makeKeyAndOrderFront_(None)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)

    def set_status(self, value: str) -> None:
        self.status_label.setStringValue_(value)

    def set_metrics(self, packet: dict) -> None:
        self.metrics_label.setStringValue_(
            f"P {packet['p']}%   E {packet['e']}%   MEM {packet['mem_gb']:.1f} GB"
        )

    def set_running(self, running: bool) -> None:
        self.bridge_button.setTitle_("Stop Bridge" if running else "Start Bridge")

    def set_login(self, enabled: bool, available: bool) -> None:
        self.login_checkbox.setState_(
            NSControlStateValueOn if enabled else NSControlStateValueOff
        )
        self.login_checkbox.setEnabled_(available)

    def refresh_ports(self, ports: list[str], selected: Optional[str]) -> None:
        self.ports = [None, *ports]
        titles = ["Automatic", *(Path(port).name for port in ports)]
        if selected is not None and selected not in ports:
            self.ports.append(selected)
            titles.append(f"{Path(selected).name} (Unavailable)")

        self.port_popup.removeAllItems()
        self.port_popup.addItemsWithTitles_(titles)
        selected_index = self.ports.index(selected) if selected in self.ports else 0
        self.port_popup.selectItemAtIndex_(selected_index)


class ESP32MonitorApp(rumps.App):
    def __init__(self) -> None:
        super().__init__(APP_NAME, title="ESP32", quit_button=None)
        self.config = load_config()
        self.current_status = "Stopped"
        self.events: queue.Queue = queue.Queue(maxsize=32)
        self.worker: Optional[BridgeWorker] = None
        self.generation = 0

        self.status_item = rumps.MenuItem("Status: Stopped")
        self.latest_item = rumps.MenuItem("P --%   E --%   MEM --.- GB")
        self.show_item = rumps.MenuItem("Show Window", callback=self.show_window)
        self.toggle_item = rumps.MenuItem("Start Bridge", callback=self.toggle_bridge)
        self.port_menu = rumps.MenuItem("Serial Port")
        self.refresh_item = rumps.MenuItem("Refresh Serial Ports", callback=self.refresh_ports)
        self.login_item = rumps.MenuItem("Launch at Login", callback=self.toggle_login)
        self.log_item = rumps.MenuItem("Open Log", callback=self.open_log)
        self.quit_item = rumps.MenuItem("Quit", callback=self.quit_app, key="q")

        self.menu = [
            self.status_item,
            self.latest_item,
            None,
            self.show_item,
            self.toggle_item,
            self.port_menu,
            self.refresh_item,
            None,
            self.login_item,
            self.log_item,
            None,
            self.quit_item,
        ]
        self.refresh_ports()
        self.update_login_item()
        self.status_window = StatusWindow(self)
        self.status_window.refresh_ports(serial_candidates(), self.config["port"])
        self.status_window.set_login(self.login_item.state == 1, self.login_service() is not None)
        self._reopen_callback = self.show_window

        self.poll_timer = rumps.Timer(self.poll_events, 0.25)
        self.poll_timer.start()
        rumps.events.before_quit.register(self.before_quit)
        rumps.events.before_start.register(self.finish_launch)

        if self.config["running"]:
            self.start_bridge()

    def set_status(self, value: str) -> None:
        self.current_status = value
        self.status_item.title = f"Status: {value}"
        if hasattr(self, "status_window"):
            self.status_window.set_status(value)
        self.update_menu_bar_status()

    def update_menu_bar_status(self) -> None:
        if not hasattr(self, "_nsapp") or not hasattr(self._nsapp, "nsstatusitem"):
            return

        status = self.current_status.lower()
        if status.startswith("connected"):
            symbol, color = "checkmark.circle.fill", NSColor.systemGreenColor()
        elif status.startswith("waiting") or status.startswith("starting"):
            symbol, color = "exclamationmark.triangle.fill", NSColor.systemOrangeColor()
        elif status == "stopped":
            symbol, color = "pause.circle", NSColor.secondaryLabelColor()
        else:
            symbol, color = "xmark.octagon.fill", NSColor.systemRedColor()

        image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(
            symbol, f"ESP32 Monitor: {self.current_status}"
        )
        if image is not None:
            size = NSImageSymbolConfiguration.configurationWithPointSize_weight_(
                15, NSFontWeightSemibold
            )
            tint = NSImageSymbolConfiguration.configurationWithHierarchicalColor_(color)
            image = image.imageWithSymbolConfiguration_(
                size.configurationByApplyingConfiguration_(tint)
            )
            image.setTemplate_(False)
            button = self._nsapp.nsstatusitem.button()
            button.setImage_(image)
            button.setToolTip_(f"ESP32 Monitor: {self.current_status}")

    def finish_launch(self, _sender=None) -> None:
        self.update_menu_bar_status()
        self.show_window()

    def show_window(self, _sender=None) -> None:
        self.status_window.show()

    def start_bridge(self) -> None:
        if self.worker is not None and self.worker.is_alive():
            return
        self.generation += 1
        self.worker = BridgeWorker(self.generation, self.config["port"], self.events)
        self.worker.start()
        self.config["running"] = True
        save_config(self.config)
        self.toggle_item.title = "Stop Bridge"
        if hasattr(self, "status_window"):
            self.status_window.set_running(True)
        self.set_status("Starting")

    def stop_bridge(self) -> None:
        worker = self.worker
        self.worker = None
        self.generation += 1
        if worker is not None:
            worker.stop()
            worker.join(timeout=2.0)
        self.config["running"] = False
        save_config(self.config)
        self.toggle_item.title = "Start Bridge"
        if hasattr(self, "status_window"):
            self.status_window.set_running(False)
        self.set_status("Stopped")

    def restart_bridge(self) -> None:
        was_running = bool(self.config["running"])
        self.stop_bridge()
        if was_running:
            self.start_bridge()

    def toggle_bridge(self, _sender) -> None:
        if self.worker is not None and self.worker.is_alive():
            self.stop_bridge()
        else:
            self.start_bridge()

    def refresh_ports(self, _sender=None) -> None:
        selected = self.config["port"]
        ports = serial_candidates()
        if len(self.port_menu) > 0:
            self.port_menu.clear()

        automatic = rumps.MenuItem("Automatic", callback=self.select_port)
        automatic.port_value = None
        automatic.state = int(selected is None)
        self.port_menu.add(automatic)

        for port in ports:
            item = rumps.MenuItem(Path(port).name, callback=self.select_port)
            item.port_value = port
            item.state = int(port == selected)
            self.port_menu.add(item)

        if selected is not None and selected not in ports:
            self.port_menu.add(None)
            unavailable = rumps.MenuItem(
                f"{Path(selected).name} (Unavailable)", callback=self.select_port
            )
            unavailable.port_value = selected
            unavailable.state = 1
            self.port_menu.add(unavailable)
        if hasattr(self, "status_window"):
            self.status_window.refresh_ports(ports, selected)

    def select_port(self, sender) -> None:
        self.select_port_value(getattr(sender, "port_value", None))

    def select_port_value(self, port: Optional[str]) -> None:
        if port == self.config["port"]:
            return
        self.config["port"] = port
        save_config(self.config)
        self.refresh_ports()
        if self.config["running"]:
            self.restart_bridge()

    def poll_events(self, _timer) -> None:
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event["generation"] != self.generation:
                continue
            if event["kind"] == "state":
                self.set_status(event["value"])
            elif event["kind"] == "sample":
                packet = event["packet"]
                self.latest_item.title = (
                    f"P {packet['p']}%   E {packet['e']}%   MEM {packet['mem_gb']:.1f} GB"
                )
                self.status_window.set_metrics(packet)

    def login_service(self):
        if not getattr(sys, "frozen", False):
            return None
        try:
            import ServiceManagement

            return ServiceManagement.SMAppService.mainAppService()
        except (ImportError, AttributeError):
            return None

    def update_login_item(self) -> None:
        service = self.login_service()
        if service is None:
            self.login_item.title = "Launch at Login (Built App Only)"
            self.login_item.state = 0
            self.login_item.set_callback(None)
            return

        import ServiceManagement

        self.login_item.set_callback(self.toggle_login)
        status = service.status()
        self.login_item.state = int(status == ServiceManagement.SMAppServiceStatusEnabled)
        self.login_item.title = (
            "Launch at Login (Approval Required)"
            if status == ServiceManagement.SMAppServiceStatusRequiresApproval
            else "Launch at Login"
        )
        if hasattr(self, "status_window"):
            self.status_window.set_login(
                status == ServiceManagement.SMAppServiceStatusEnabled, True
            )

    def toggle_login(self, _sender) -> None:
        service = self.login_service()
        if service is None:
            return

        import ServiceManagement

        status = service.status()
        if status == ServiceManagement.SMAppServiceStatusRequiresApproval:
            ServiceManagement.SMAppService.openSystemSettingsLoginItems()
            return

        if status == ServiceManagement.SMAppServiceStatusEnabled:
            success, error = service.unregisterAndReturnError_(None)
        else:
            success, error = service.registerAndReturnError_(None)
        if not success:
            description = str(error.localizedDescription()) if error is not None else "Unknown error"
            LOGGER.error("Unable to update login item: %s", description)
            rumps.alert("Launch at Login", description)
        self.update_login_item()

    def open_log(self, _sender) -> None:
        NSWorkspace.sharedWorkspace().openURL_(NSURL.fileURLWithPath_(str(LOG_PATH)))

    def before_quit(self, _sender=None) -> None:
        worker = self.worker
        self.worker = None
        if worker is not None:
            worker.stop()
            worker.join(timeout=2.0)

    def quit_app(self, _sender) -> None:
        rumps.quit_application()


def main() -> int:
    if sys.platform != "darwin":
        print("ESP32 Monitor.app supports macOS only.", file=sys.stderr)
        return 2
    ESP32MonitorApp().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
