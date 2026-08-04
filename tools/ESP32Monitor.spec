# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


tools_dir = Path(SPECPATH)

a = Analysis(
    [str(tools_dir / "mac_monitor_app.py")],
    pathex=[str(tools_dir)],
    binaries=[],
    datas=[],
    hiddenimports=["ServiceManagement"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ESP32 Monitor",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="ESP32 Monitor",
)

app = BUNDLE(
    coll,
    name="ESP32 Monitor.app",
    icon=None,
    bundle_identifier="local.esp32-monitor",
    info_plist={
        "CFBundleDisplayName": "ESP32 Monitor",
        "LSUIElement": True,
        "NSHighResolutionCapable": True,
    },
)
