#!/usr/bin/env python3
"""Send macOS hardware and Codex activity to the ESP32 dashboard."""

from __future__ import annotations

import argparse
import ctypes
import fcntl
import glob
import json
import os
import re
import sqlite3
import struct
import subprocess
import sys
import termios
import time
from datetime import datetime
from pathlib import Path
from typing import Optional


PROCESSOR_CPU_LOAD_INFO = 2
CPU_STATE_IDLE = 2
CPU_STATE_MAX = 4


def sysctl_value(name: str) -> str:
    result = subprocess.run(
        ["/usr/sbin/sysctl", "-n", name],
        check=True,
        capture_output=True,
        text=True,
        timeout=2,
    )
    return result.stdout.strip()


class MacCpuSampler:
    def __init__(self, core_order: str) -> None:
        self.libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        self.libc.mach_host_self.restype = ctypes.c_uint
        self.libc.host_processor_info.argtypes = [
            ctypes.c_uint,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_uint),
            ctypes.POINTER(ctypes.POINTER(ctypes.c_int)),
            ctypes.POINTER(ctypes.c_uint),
        ]
        self.libc.host_processor_info.restype = ctypes.c_int
        self.libc.vm_deallocate.argtypes = [ctypes.c_uint, ctypes.c_uint64, ctypes.c_uint64]
        self.libc.vm_deallocate.restype = ctypes.c_int
        self.task_self = ctypes.c_uint.in_dll(self.libc, "mach_task_self_").value
        self.p_count = int(sysctl_value("hw.perflevel0.logicalcpu"))
        self.e_count = int(sysctl_value("hw.perflevel1.logicalcpu"))
        self.core_order = core_order
        self.previous = self._ticks()

    def _ticks(self) -> list[tuple[int, int, int, int]]:
        cpu_count = ctypes.c_uint()
        info_count = ctypes.c_uint()
        info = ctypes.POINTER(ctypes.c_int)()
        result = self.libc.host_processor_info(
            self.libc.mach_host_self(),
            PROCESSOR_CPU_LOAD_INFO,
            ctypes.byref(cpu_count),
            ctypes.byref(info),
            ctypes.byref(info_count),
        )
        if result != 0:
            raise RuntimeError(f"host_processor_info failed: {result}")

        values = [int(info[index]) & 0xFFFFFFFF for index in range(info_count.value)]
        byte_count = info_count.value * ctypes.sizeof(ctypes.c_int)
        self.libc.vm_deallocate(self.task_self, ctypes.cast(info, ctypes.c_void_p).value, byte_count)
        return [
            tuple(values[index : index + CPU_STATE_MAX])
            for index in range(0, cpu_count.value * CPU_STATE_MAX, CPU_STATE_MAX)
        ]

    def sample(self) -> tuple[int, int]:
        current = self._ticks()
        usages: list[float] = []
        for old, new in zip(self.previous, current):
            delta = [((new[index] - old[index]) & 0xFFFFFFFF) for index in range(CPU_STATE_MAX)]
            total = sum(delta)
            usages.append(0.0 if total == 0 else 100.0 * (total - delta[CPU_STATE_IDLE]) / total)
        self.previous = current

        if self.core_order == "p-first":
            p_values = usages[: self.p_count]
            e_values = usages[self.p_count : self.p_count + self.e_count]
        else:
            e_values = usages[: self.e_count]
            p_values = usages[self.e_count : self.e_count + self.p_count]

        average = lambda values: round(sum(values) / len(values)) if values else 0
        return average(p_values), average(e_values)


def memory_used_gb() -> float:
    total = int(sysctl_value("hw.memsize"))
    result = subprocess.run(
        ["/usr/bin/vm_stat"], check=True, capture_output=True, text=True, timeout=2
    ).stdout
    page_match = re.search(r"page size of (\d+) bytes", result)
    page_size = int(page_match.group(1)) if page_match else 4096
    pages: dict[str, int] = {}
    for line in result.splitlines():
        match = re.match(r"([^:]+):\s+([0-9.]+)", line)
        if match:
            pages[match.group(1)] = int(match.group(2).replace(".", ""))

    # Activity Monitor treats free and file-backed cached pages as available.
    # vm_stat's inactive/speculative/purgeable values overlap other categories,
    # so subtracting them separately under-reports "Memory Used".
    available_pages = pages.get("Pages free", 0) + pages.get("File-backed pages", 0)
    used = max(0, total - available_pages * page_size)
    return round(used / (1024**3), 1)


def swap_used_gb() -> float:
    value = sysctl_value("vm.swapusage")
    used_match = re.search(r"used = ([0-9.]+)([MGT])", value)
    if not used_match:
        return 0.0

    factors = {"M": 1.0, "G": 1024.0, "T": 1024.0 * 1024.0}
    used = float(used_match.group(1)) * factors[used_match.group(2)]
    return round(used / 1024.0, 1)


def default_codex_database() -> Path:
    candidates = [
        Path.home() / ".codex/state_5.sqlite",
        Path.home() / ".codex/sqlite/state_5.sqlite",
    ]
    return next((path for path in candidates if path.exists()), candidates[0])


def display_title(title: str, max_utf8_bytes: int = 96) -> str:
    normalized = " ".join((title or "").split()) or "暂无 Codex 任务"
    encoded = normalized.encode("utf-8")[:max_utf8_bytes]
    return encoded.decode("utf-8", errors="ignore")


class CodexMonitor:
    def __init__(self, database: Path, title_override: Optional[str]) -> None:
        self.database = database
        self.title_override = title_override
        self.rollout: Optional[Path] = None
        self.offset = 0
        self.active = False
        self.started_at = 0
        self.completed_at = 0.0
        self.status = "idle"
        self.stage = "就绪"

    def _consume_events(self, path: Path) -> None:
        if not path.exists():
            return
        if path != self.rollout or path.stat().st_size < self.offset:
            self.rollout = path
            self.offset = 0
            self.active = False
            self.started_at = 0
            self.completed_at = 0.0
            self.status = "idle"
            self.stage = "就绪"

        with path.open("rb") as stream:
            stream.seek(self.offset)
            for line in stream:
                try:
                    event = json.loads(line)
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue

                payload = event.get("payload", {})
                event_type = event.get("type", "")
                payload_type = payload.get("type", "")
                if event_type == "event_msg" and payload_type == "task_started":
                    self.active = True
                    self.started_at = int(payload.get("started_at", time.time()))
                    self.status = "running"
                    self.stage = "启动任务"
                elif event_type == "event_msg" and payload_type == "task_complete":
                    self.active = False
                    self.status = "success"
                    self.stage = "任务完成"
                    timestamp = event.get("timestamp", "").replace("Z", "+00:00")
                    try:
                        self.completed_at = datetime.fromisoformat(timestamp).timestamp()
                    except ValueError:
                        self.completed_at = time.time()
                elif self.active and event_type == "response_item" and payload_type == "custom_tool_call":
                    self.status = "running"
                    self.stage = "调用工具"
                elif self.active and event_type == "event_msg" and payload_type == "agent_reasoning":
                    self.status = "running"
                    self.stage = "编码中"
                elif self.active and event_type == "event_msg" and payload_type == "agent_message":
                    self.status = "running"
                    self.stage = "更新任务"

                tool_name = str(payload.get("name", "")) + str(payload.get("tool_name", ""))
                if self.active and ("request_user_input" in tool_name or "approval" in tool_name):
                    self.status = "waiting"
                    self.stage = "等待输入"
                elif payload_type in ("turn_aborted", "error"):
                    self.active = False
                    self.status = "error"
                    self.stage = "任务停止"
            self.offset = stream.tell()

    def sample(self) -> tuple[str, str, str, int]:
        if not self.database.exists():
            return "idle", "未检测到 Codex", "就绪", 0

        try:
            uri = f"file:{self.database}?mode=ro"
            with sqlite3.connect(uri, uri=True, timeout=0.2) as database:
                row = database.execute(
                    "SELECT title, rollout_path FROM threads "
                    "WHERE archived = 0 ORDER BY updated_at_ms DESC LIMIT 1"
                ).fetchone()
        except sqlite3.Error:
            return "waiting", "Codex 数据库忙", "等待中", 0

        if not row:
            return "idle", "暂无 Codex 任务", "就绪", 0

        title = display_title(self.title_override or row[0])
        self._consume_events(Path(row[1]))
        if self.active:
            elapsed = max(0, int(time.time()) - self.started_at)
        else:
            elapsed = max(0, int(self.completed_at) - self.started_at) if self.started_at else 0
            if self.status == "success" and time.time() - self.completed_at > 30:
                self.status = "idle"
                self.stage = "就绪"
                elapsed = 0
        return self.status, title, self.stage, elapsed


def serial_candidates() -> list[str]:
    patterns = (
        "/dev/cu.wchusbserial*",
        "/dev/cu.usbserial*",
        "/dev/cu.SLAB_USBtoUART*",
        "/dev/cu.usbmodem*",
    )
    return [path for pattern in patterns for path in sorted(glob.glob(pattern))]


class SerialWriter:
    def __init__(self, port: Optional[str], baud: int) -> None:
        self.requested_port = port
        self.baud = baud
        self.fd: Optional[int] = None
        self.connected_port: Optional[str] = None

    def _connect(self) -> None:
        port = self.requested_port
        if not port:
            candidates = serial_candidates()
            if not candidates:
                raise FileNotFoundError("no ESP32 serial port found")
            port = candidates[0]

        fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        attributes = termios.tcgetattr(fd)
        attributes[0] = 0
        attributes[1] = 0
        attributes[2] = termios.CLOCAL | termios.CREAD | termios.CS8
        attributes[3] = 0
        speed_name = f"B{self.baud}"
        if not hasattr(termios, speed_name):
            os.close(fd)
            raise ValueError(f"unsupported baud rate: {self.baud}")
        speed = getattr(termios, speed_name)
        attributes[4] = speed
        attributes[5] = speed
        termios.tcsetattr(fd, termios.TCSANOW, attributes)
        modem_lines = struct.pack("I", termios.TIOCM_DTR | termios.TIOCM_RTS)
        fcntl.ioctl(fd, termios.TIOCMBIC, modem_lines)
        termios.tcflush(fd, termios.TCIOFLUSH)
        os.set_blocking(fd, True)
        self.fd = fd
        self.connected_port = port
        print(f"Connected to {port} at {self.baud} baud", file=sys.stderr)

    def write(self, packet: dict) -> None:
        payload = (
            json.dumps(packet, separators=(",", ":"), ensure_ascii=False) + "\n"
        ).encode("utf-8")
        try:
            if self.fd is None:
                self._connect()
            assert self.fd is not None
            os.write(self.fd, payload)
        except OSError as error:
            self.close()
            raise ConnectionError(str(error)) from error

    def close(self) -> None:
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
        self.fd = None
        self.connected_port = None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="UART device, for example /dev/cu.wchusbserial110")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--core-order", choices=("e-first", "p-first"), default="e-first")
    parser.add_argument("--codex-db", type=Path, default=default_codex_database())
    parser.add_argument("--task-title", help="title shown instead of the current Codex task title")
    parser.add_argument("--dry-run", action="store_true", help="print packets instead of opening UART")
    parser.add_argument("--once", action="store_true", help="send one packet and exit")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if sys.platform != "darwin":
        print("This collector currently supports macOS only.", file=sys.stderr)
        return 2
    if args.interval < 0.2:
        print("--interval must be at least 0.2 seconds", file=sys.stderr)
        return 2

    cpu = MacCpuSampler(args.core_order)
    codex = CodexMonitor(args.codex_db.expanduser(), args.task_title)
    serial = None if args.dry_run else SerialWriter(args.port, args.baud)
    time.sleep(0.25)

    try:
        while True:
            cycle_started = time.monotonic()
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

            if args.dry_run:
                print(json.dumps(packet, ensure_ascii=False))
            else:
                try:
                    assert serial is not None
                    serial.write(packet)
                except (ConnectionError, FileNotFoundError) as error:
                    print(f"Serial unavailable: {error}; retrying", file=sys.stderr)

            if args.once:
                break
            time.sleep(max(0, args.interval - (time.monotonic() - cycle_started)))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
