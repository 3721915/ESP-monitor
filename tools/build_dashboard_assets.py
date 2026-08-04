#!/usr/bin/env python3
"""Build the 480x320 LVGL dashboard assets from the editable PNG/SVG resource pack."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LAYOUT = (
    PROJECT_ROOT
    / "lvgl_320x480_ui_resources"
    / "layout_landscape_480x320.json"
)
OUTPUT_DIR = PROJECT_ROOT / "main" / "assets" / "dashboard_generated"
HEADER_PATH = PROJECT_ROOT / "main" / "APP" / "dashboard_layout.h"


def render_rgba(
    magick: str,
    source: Path,
    width: int,
    height: int,
    rotation: int = 0,
) -> bytes:
    command = [magick, "-background", "none", str(source), "-alpha", "on"]
    if rotation:
        command.extend(["-rotate", str(rotation)])
    command.extend(["-resize", f"{width}x{height}!", "-depth", "8", "rgba:-"])
    result = subprocess.run(
        command,
        check=True,
        capture_output=True,
    )
    expected = width * height * 4
    if len(result.stdout) != expected:
        raise RuntimeError(
            f"Unexpected RGBA size for {source}: {len(result.stdout)} != {expected}"
        )
    return result.stdout


def composite_rgba(
    destination: bytearray,
    destination_width: int,
    source: bytes,
    x: int,
    y: int,
    width: int,
    height: int,
) -> None:
    for row in range(height):
        destination_row = ((y + row) * destination_width + x) * 4
        source_row = row * width * 4
        for column in range(width):
            source_index = source_row + column * 4
            destination_index = destination_row + column * 4
            alpha = source[source_index + 3]
            if alpha == 0:
                continue
            inverse = 255 - alpha
            for channel in range(3):
                destination[destination_index + channel] = (
                    source[source_index + channel] * alpha
                    + destination[destination_index + channel] * inverse
                    + 127
                ) // 255
            destination[destination_index + 3] = 255


def rounded_rect_coverage(
    pixel_x: float,
    pixel_y: float,
    width: float,
    height: float,
    radius: float,
) -> float:
    half_width = width / 2.0
    half_height = height / 2.0
    radius = max(0.0, min(radius, half_width, half_height))
    offset_x = abs(pixel_x - half_width) - (half_width - radius)
    offset_y = abs(pixel_y - half_height) - (half_height - radius)
    outside = (
        max(offset_x, 0.0) ** 2 + max(offset_y, 0.0) ** 2
    ) ** 0.5
    distance = outside + min(max(offset_x, offset_y), 0.0) - radius
    return max(0.0, min(1.0, 0.5 - distance))


def render_panel_rgba(width: int, height: int, radius: int, style: dict) -> bytes:
    """Render an exact-size translucent card without stretching corner geometry."""
    fill_top = style["fill_top"]
    fill_bottom = style["fill_bottom"]
    border = style["border"]
    border_width = float(style.get("border_width", 1))
    output = bytearray(width * height * 4)

    for row in range(height):
        ratio = row / max(1, height - 1)
        fill = [
            round(fill_top[channel] * (1.0 - ratio) + fill_bottom[channel] * ratio)
            for channel in range(4)
        ]
        for column in range(width):
            pixel_x = column + 0.5
            pixel_y = row + 0.5
            outer = rounded_rect_coverage(pixel_x, pixel_y, width, height, radius)
            if outer == 0:
                continue
            inner = rounded_rect_coverage(
                pixel_x - border_width,
                pixel_y - border_width,
                width - border_width * 2,
                height - border_width * 2,
                max(0.0, radius - border_width),
            )
            ring = max(0.0, outer - inner)
            fill_alpha = fill[3] * outer / 255.0
            border_alpha = border[3] * ring / 255.0
            alpha = border_alpha + fill_alpha * (1.0 - border_alpha)
            index = (row * width + column) * 4
            if alpha == 0:
                continue
            for channel in range(3):
                premultiplied = (
                    border[channel] * border_alpha
                    + fill[channel] * fill_alpha * (1.0 - border_alpha)
                )
                output[index + channel] = round(premultiplied / alpha)
            output[index + 3] = round(alpha * 255)
    return bytes(output)


def rgb565(r: int, g: int, b: int) -> int:
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def to_rgb565(rgba: bytes) -> bytes:
    output = bytearray(len(rgba) // 2)
    target = 0
    for source in range(0, len(rgba), 4):
        color = rgb565(rgba[source], rgba[source + 1], rgba[source + 2])
        output[target] = color & 0xFF
        output[target + 1] = color >> 8
        target += 2
    return bytes(output)


def to_rgb565a8(rgba: bytes) -> bytes:
    output = bytearray(len(rgba) * 3 // 4)
    target = 0
    for source in range(0, len(rgba), 4):
        color = rgb565(rgba[source], rgba[source + 1], rgba[source + 2])
        output[target] = color & 0xFF
        output[target + 1] = color >> 8
        output[target + 2] = rgba[source + 3]
        target += 3
    return bytes(output)


def write_preview(magick: str, rgba: bytes, width: int, height: int, path: Path) -> None:
    subprocess.run(
        [
            magick,
            "-size",
            f"{width}x{height}",
            "-depth",
            "8",
            "rgba:-",
            str(path),
        ],
        input=rgba,
        check=True,
    )


def write_layout_header(layout: dict) -> None:
    screen = layout["screen"]
    lines = [
        "#ifndef DASHBOARD_LAYOUT_H",
        "#define DASHBOARD_LAYOUT_H",
        "",
        "/* Generated by tools/build_dashboard_assets.py. */",
        f"#define UI_SCREEN_WIDTH {screen['width']}",
        f"#define UI_SCREEN_HEIGHT {screen['height']}",
    ]

    for name, icon in layout["icons"].items():
        prefix = f"UI_ICON_{name.upper()}"
        lines.extend(
            [
                f"#define {prefix}_X {icon['x']}",
                f"#define {prefix}_Y {icon['y']}",
                f"#define {prefix}_W {icon['w']}",
                f"#define {prefix}_H {icon['h']}",
            ]
        )

    for name, value in layout["constants"].items():
        lines.append(f"#define {name} {value}")

    lines.extend(["", "#endif", ""])
    HEADER_PATH.write_text("\n".join(lines), encoding="ascii")


def build(layout_path: Path, magick: str) -> None:
    layout = json.loads(layout_path.read_text(encoding="utf-8"))
    source_root = layout_path.parent
    width = int(layout["screen"]["width"])
    height = int(layout["screen"]["height"])
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    background = layout["background"]
    canvas = bytearray(
        render_rgba(
            magick,
            source_root / background["source"],
            width,
            height,
            int(background.get("rotate", 0)),
        )
    )
    for panel in layout["panels"]:
        panel_rgba = render_panel_rgba(
            int(panel["w"]),
            int(panel["h"]),
            int(panel.get("radius", 0)),
            layout["panel_styles"][panel["style"]],
        )
        composite_rgba(
            canvas,
            width,
            panel_rgba,
            int(panel["x"]),
            int(panel["y"]),
            int(panel["w"]),
            int(panel["h"]),
        )
    (OUTPUT_DIR / background["output"]).write_bytes(to_rgb565(canvas))

    preview = bytearray(canvas)
    for icon in layout["icons"].values():
        icon_rgba = render_rgba(
            magick,
            source_root / icon["source"],
            int(icon["w"]),
            int(icon["h"]),
        )
        (OUTPUT_DIR / icon["output"]).write_bytes(to_rgb565a8(icon_rgba))
        composite_rgba(
            preview,
            width,
            icon_rgba,
            int(icon["x"]),
            int(icon["y"]),
            int(icon["w"]),
            int(icon["h"]),
        )

    write_preview(
        magick,
        preview,
        width,
        height,
        source_root / "preview_480x320.png",
    )
    write_layout_header(layout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", type=Path, default=DEFAULT_LAYOUT)
    parser.add_argument("--magick", default=shutil.which("magick"))
    args = parser.parse_args()
    if not args.magick:
        parser.error("ImageMagick 'magick' was not found")
    build(args.layout.resolve(), args.magick)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
