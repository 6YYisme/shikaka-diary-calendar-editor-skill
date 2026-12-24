#!/usr/bin/env python3
"""Render a NOSH-style food diary long card.

This renderer is the deterministic layout engine for the skill.  It takes a
JSON manifest describing the diary (date, total/target kcal, and food items)
plus transparent food cutout PNGs, and draws the NOSH card with a paper
background, two staggered columns, dotted/dashed sticker outlines, kcal tags
and Chinese food names.

The sticker outline is fully configurable through config/nosh_style.json or
the command line (e.g. --dot-size, --dash-width, --outline-style).
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import random
import re
import sys
from collections import deque
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Defaults / configuration
# ---------------------------------------------------------------------------

DEFAULTS: Dict[str, Any] = {
    "canvas": {
        "width": 1080,
        "height": "auto",
        "min_height": 1707,
        "background": "#F8F4EB",
        "paper_texture": 0.35,
        "paper_fibers": 0.18,
        "horizontal_line_gap": 190,
        "horizontal_line_color": "#E8DFD2",
        "horizontal_line_alpha": 0.35,
        "seed": 20261223,
        "bottom_margin": 80,
    },
    "colors": {
        "text": "#6B4C38",
        "text_soft": "#B9AA9B",
        "text_light": "#8D7866",
        "kcal_tag_bg": "#F8E6D7",
        "kcal_tag_border": "#FFFDF8",
        "pill_bg": "#EDE2D4",
        "left_dot": "#D8CCBD",
        "sticker_white": "#FFFEFC",
        "shadow": "#5B4332",
    },
    "header": {
        "margin_x": 66,
        "top": 52,
        "date_size": 34,
        "date_label_size": 25,
        "date_label_gap": 14,
        "total_size": 86,
        "target_size": 52,
        "kcal_size": 28,
        "total_gap": 20,
        "brand_size": 40,
        "brand_gap": 22,
        "pill_font_size": 28,
        "pill_height": 58,
        "pill_padding_x": 22,
        "pill_radius": 29,
    },
    "layout": {
        "content_top": 250,
        "left_column_center": 305,
        "right_column_center": 790,
        "column_width": 380,
        "max_sticker_height": 350,
        "row_gap": 48,
        "name_gap": 24,
        "name_size": 44,
        "name_line_height": 58,
        "right_column_stagger": 0,
        "left_dots_x": 62,
        "left_dot_radius": 9,
        "left_dot_gap": 115,
        "left_dot_start_y": 292,
        "left_dot_outline_width": 2,
        "left_dot_end_margin": 170,
        "show_dot_numbers": False,
    },
    "sticker": {
        "style": "dotted",
        "border_pad": 12,
        "outline_offset": 5,
        "dot_size": 6,
        "dot_gap": 12,
        "dash_width": 4,
        "dash_length": 14,
        "dash_gap": 10,
        "wobble_amplitude": 2.5,
        "wobble_wavelength": 90,
        "shadow_opacity": 0.14,
        "shadow_blur": 7,
        "shadow_offset": [2, 5],
        "supersample": 2,
    },
    "kcal_tag": {
        "font_size": 30,
        "padding_x": 18,
        "padding_y": 10,
        "radius": 18,
        "border_width": 3,
        "shadow_opacity": 0.10,
        "shadow_blur": 4,
        "shadow_offset": [0, 2],
        "format": "{kcal}kcal",
        "tail": True,
    },
    "font": {
        "path": "fonts/Yozai-Medium.ttf",
        "fallback": [
            "/System/Library/Fonts/Supplemental/Hannotate.ttc",
            "/System/Library/Fonts/Supplemental/Yuanti.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        ],
        "index": 0,
    },
    "brand": {"font_path": None, "show": True},
    "label": {"show": True},
    "auto_cutout": True,
    "auto_cutout_tolerance": 60,
}

# 8-neighbour directions, clockwise in screen coordinates (y grows down).
DIRS = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)]


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def hex_to_rgb(value: str) -> Tuple[int, int, int]:
    value = value.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def resolve_relative(base_dir: Path, value: str) -> Path:
    p = Path(value).expanduser()
    if not p.is_absolute():
        p = base_dir / p
    return p


# ---------------------------------------------------------------------------
# Fonts and simple text helpers
# ---------------------------------------------------------------------------


def find_font(style: Dict[str, Any], root: Path, cli_font: Optional[str]) -> Path:
    candidates: List[Path] = []
    if cli_font:
        candidates.append(Path(cli_font).expanduser())
    font_cfg = style.get("font", {})
    configured = font_cfg.get("path")
    if configured:
        candidates.append(resolve_relative(root, configured))
    for item in font_cfg.get("fallback", []) or []:
        candidates.append(Path(item).expanduser())
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        "找不到可用字体。请在 config/nosh_style.json 的 font.path 指定字体，"
        "或用 --font 传入可用的中文圆体/手写体字体文件。"
    )


def font_for(path: Path, size: int, index: int = 0) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(str(path), size, index=index)
    except OSError:
        return ImageFont.truetype(str(path), size)


def text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> int:
    if not text:
        return 0
    bbox = draw.textbbox((0, 0), text, font=font)
    return int(bbox[2] - bbox[0])


def format_date(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if "年" in text:
        return text
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", text)
    if m:
        return f"{int(m.group(1))}年{int(m.group(2))}月{int(m.group(3))}日"
    return text


def wrap_text(text: str, draw: ImageDraw.ImageDraw, font: ImageFont.FreeTypeFont, max_width: int) -> List[str]:
    """Greedy character-level wrapping, good enough for short food names."""
    if not text:
        return []
    lines: List[str] = []
    current = ""
    for ch in text:
        trial = current + ch
        if current and text_width(draw, trial, font) > max_width:
            lines.append(current)
            current = ch
        else:
            current = trial
    if current:
        lines.append(current)
    return lines or [text]


def fit_name(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_path: Path,
    base_size: int,
    min_size: int,
    max_width: int,
    line_height: int,
    font_index: int,
) -> Tuple[List[str], ImageFont.FreeTypeFont, int, int]:
    """Return (lines, font, font_size, name_height)."""
    size = base_size
    while size >= min_size:
        font = font_for(font_path, size, font_index)
        if text_width(draw, text, font) <= max_width:
            return [text], font, size, line_height
        size -= 2
    font = font_for(font_path, min_size, font_index)
    lines = wrap_text(text, draw, font, max_width)
    return lines, font, min_size, line_height * max(1, len(lines))


# ---------------------------------------------------------------------------
# Food image loading / cutout
# ---------------------------------------------------------------------------


def fill_holes(mask: np.ndarray) -> np.ndarray:
    """Fill background regions that are not connected to the image border."""
    h, w = mask.shape
    background = ~mask
    visited = np.zeros_like(background, dtype=bool)
    dq: deque[Tuple[int, int]] = deque()
    for x in range(w):
        for y in (0, h - 1):
            if background[y, x] and not visited[y, x]:
                visited[y, x] = True
                dq.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if background[y, x] and not visited[y, x]:
                visited[y, x] = True
                dq.append((y, x))
    while dq:
        y, x = dq.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and background[ny, nx] and not visited[ny, nx]:
                visited[ny, nx] = True
                dq.append((ny, nx))
    return ~visited


def label_components(mask: np.ndarray, min_area: int = 60) -> List[np.ndarray]:
    """Return boolean masks for 8-connected components above min_area."""
    h, w = mask.shape
    visited = np.zeros_like(mask, dtype=bool)
    components: List[np.ndarray] = []
    # Iterate over foreground coordinates; this is fine for the modest image sizes.
    for y, x in np.argwhere(mask):
        if visited[y, x]:
            continue
        comp = np.zeros_like(mask, dtype=bool)
        dq: deque[Tuple[int, int]] = deque([(int(y), int(x))])
        visited[y, x] = True
        comp[y, x] = True
        count = 0
        while dq:
            cy, cx = dq.popleft()
            count += 1
            for dy, dx in DIRS:
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    comp[ny, nx] = True
                    dq.append((ny, nx))
        if count >= min_area:
            components.append(comp)
    return components


def remove_uniform_background(img: Image.Image, tolerance: int = 36) -> Image.Image:
    """Try to key out a flat background connected to the image border."""
    rgb = np.array(img.convert("RGB"), dtype=np.int16)
    h, w, _ = rgb.shape
    border = np.concatenate(
        [
            rgb[:8, :, :].reshape(-1, 3),
            rgb[-8:, :, :].reshape(-1, 3),
            rgb[:, :8, :].reshape(-1, 3),
            rgb[:, -8:, :].reshape(-1, 3),
        ],
        axis=0,
    ).astype(np.float64)
    median = np.median(border, axis=0)
    spread = float(np.mean(np.std(border, axis=0)))
    if spread > 35:
        return img
    dist = np.sqrt(((rgb.astype(np.float64) - median) ** 2).sum(axis=2))
    background_like = dist < float(tolerance)
    visited = np.zeros((h, w), dtype=bool)
    dq: deque[Tuple[int, int]] = deque()
    for x in range(w):
        for y in (0, h - 1):
            if background_like[y, x] and not visited[y, x]:
                visited[y, x] = True
                dq.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if background_like[y, x] and not visited[y, x]:
                visited[y, x] = True
                dq.append((y, x))
    while dq:
        y, x = dq.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and background_like[ny, nx] and not visited[ny, nx]:
                visited[ny, nx] = True
                dq.append((ny, nx))
    alpha = np.where(visited, 0, 255).astype(np.uint8)
    # If keying removed too much, keep the original image.
    if (alpha > 0).mean() < 0.05:
        return img
    # Erode the keyed foreground slightly to remove the anti-aliased chroma
    # fringe that would otherwise show as a colored rim around the sticker.
    alpha_img = Image.fromarray(alpha, "L").filter(ImageFilter.MinFilter(5))
    result = img.convert("RGBA")
    result.putalpha(alpha_img)
    return result


def load_food(path: Path, auto_cutout: bool, tolerance: int) -> Image.Image:
    img = Image.open(path).convert("RGBA")
    alpha = np.array(img.getchannel("A"))
    has_transparency = bool(alpha.min() < 245)
    if not has_transparency and auto_cutout:
        img = remove_uniform_background(img, tolerance=tolerance)
        alpha = np.array(img.getchannel("A"))
        has_transparency = bool(alpha.min() < 245)
    if not has_transparency:
        # Fallback: a rounded photo card mask. The dotted outline still works,
        # but a transparent cutout PNG is strongly preferred.
        mask = Image.new("L", img.size, 0)
        d = ImageDraw.Draw(mask)
        radius = max(8, int(min(img.size) * 0.10))
        d.rounded_rectangle([0, 0, img.width, img.height], radius=radius, fill=255)
        img.putalpha(mask)
    bbox = img.getchannel("A").getbbox()
    if bbox is None:
        raise ValueError(f"食物图片透明区域为空：{path}")
    return img.crop(bbox)


# ---------------------------------------------------------------------------
# Sticker outline geometry
# ---------------------------------------------------------------------------


def moore_contour(mask: np.ndarray, max_iter: int = 500000) -> List[Tuple[int, int]]:
    """Trace the outer boundary of the topmost-leftmost component."""
    h, w = mask.shape
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return []
    y0 = int(ys.min())
    x0 = int(xs[ys == y0].min())
    start = (y0, x0)
    # The west neighbour is outside the topmost-leftmost foreground pixel.
    b = (start[0], start[1] - 1)
    direction = 4  # west
    p = start
    initial_b = b
    contour: List[Tuple[int, int]] = []
    for _ in range(max_iter):
        contour.append(p)
        found = False
        for step in range(1, 9):
            k = (direction + step) % 8
            q = (p[0] + DIRS[k][0], p[1] + DIRS[k][1])
            if 0 <= q[0] < h and 0 <= q[1] < w and mask[q[0], q[1]]:
                kb = (direction + step - 1) % 8
                b = (p[0] + DIRS[kb][0], p[1] + DIRS[kb][1])
                v = (b[0] - q[0], b[1] - q[1])
                if v in DIRS:
                    direction = DIRS.index(v)
                else:
                    direction = DIRS.index((b[0] - p[0], b[1] - p[1]))
                p = q
                found = True
                break
        if not found:
            break
        if p == start and b == initial_b and len(contour) > 10:
            break
        if p == start and len(contour) > 1000:
            break
    return contour


def resample_closed(contour: Sequence[Tuple[int, int]], step: float) -> List[Tuple[float, float]]:
    """Resample a closed contour at an approximately uniform arc length."""
    if len(contour) < 3:
        return []
    pts = np.array(contour, dtype=np.float64)[:, [1, 0]]  # (y,x) -> (x,y)
    pts = np.vstack([pts, pts[0]])
    seg = np.sqrt(((pts[1:] - pts[:-1]) ** 2).sum(axis=1))
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    total = float(cum[-1])
    if total <= 0:
        return []
    n = max(3, int(round(total / max(step, 0.01))))
    targets = np.linspace(0, total, n, endpoint=False)
    out: List[Tuple[float, float]] = []
    j = 0
    for t in targets:
        while j + 1 < len(cum) - 1 and cum[j + 1] < t:
            j += 1
        seg_len = cum[j + 1] - cum[j]
        r = (t - cum[j]) / seg_len if seg_len > 0 else 0.0
        p = pts[j] * (1.0 - r) + pts[j + 1] * r
        out.append((float(p[0]), float(p[1])))
    return out


def _normalise(vx: float, vy: float) -> Tuple[float, float]:
    length = math.hypot(vx, vy)
    if length <= 1e-9:
        return (0.0, 0.0)
    return (vx / length, vy / length)


def _contour_frame(
    pts: Sequence[Tuple[float, float]], mask: np.ndarray, scale: int
) -> Tuple[List[Tuple[float, float]], List[float]]:
    """Compute outward normals and cumulative arc lengths for a closed contour."""
    n = len(pts)
    normals: List[Tuple[float, float]] = []
    for i in range(n):
        p0 = pts[(i - 2) % n]
        p1 = pts[(i + 2) % n]
        tx, ty = _normalise(p1[0] - p0[0], p1[1] - p0[1])
        nx, ny = ty, -tx
        # Check which side is outside the mask; use a small step.
        probe = 3 * scale
        qx = int(round(pts[i][0] + nx * probe))
        qy = int(round(pts[i][1] + ny * probe))
        h, w = mask.shape
        outside = not (0 <= qx < w and 0 <= qy < h and mask[qy, qx])
        if not outside:
            nx, ny = -nx, -ny
        normals.append((nx, ny))
    seg = [
        math.hypot(pts[(i + 1) % n][0] - pts[i][0], pts[(i + 1) % n][1] - pts[i][1])
        for i in range(n)
    ]
    cum = [0.0]
    for s in seg:
        cum.append(cum[-1] + s)
    return normals, cum


def build_sticker(
    food: Image.Image,
    style: Dict[str, Any],
    colors: Dict[str, Any],
) -> Dict[str, Any]:
    """Build a white wavy sticker with a dotted/dashed contour.

    Returns a dict with the final RGBA image plus visible/food bounding boxes
    in the returned image's coordinate system.
    """
    sticker_cfg = style["sticker"]
    scale = max(1, int(sticker_cfg.get("supersample", 2)))
    border_pad = float(sticker_cfg["border_pad"])
    outline_offset = float(sticker_cfg["outline_offset"])
    dot_size = float(sticker_cfg["dot_size"])
    dot_gap = float(sticker_cfg["dot_gap"])
    dash_width = float(sticker_cfg["dash_width"])
    dash_length = float(sticker_cfg["dash_length"])
    dash_gap = float(sticker_cfg["dash_gap"])
    wobble_amp = float(sticker_cfg["wobble_amplitude"])
    wobble_wavelength = max(1.0, float(sticker_cfg["wobble_wavelength"]))
    outline_style = str(sticker_cfg.get("style", "dotted")).lower()
    shadow_opacity = float(sticker_cfg["shadow_opacity"])
    shadow_blur = float(sticker_cfg["shadow_blur"])
    shadow_offset = sticker_cfg["shadow_offset"]
    white = hex_to_rgb(colors["sticker_white"])
    shadow_color = hex_to_rgb(colors["shadow"])

    food_2x = food.resize((food.width * scale, food.height * scale), Image.LANCZOS)
    alpha_2x = np.array(food_2x.getchannel("A"))
    mask = alpha_2x > 16
    if not mask.any():
        raise ValueError("食物图片没有可见像素。")
    filled = fill_holes(mask)
    components = label_components(filled, min_area=max(60, 20 * scale))

    # Estimate the visible margin so the composition can include the shadow.
    outline_radius = max(dot_size, dash_width) / 2.0
    visible_margin = border_pad + outline_offset + outline_radius + wobble_amp + 4.0
    shadow_margin = shadow_blur * 2.0 + max(abs(shadow_offset[0]), abs(shadow_offset[1])) + 4.0
    margin = int(math.ceil((visible_margin + shadow_margin) * scale))
    W2 = food_2x.width + 2 * margin
    H2 = food_2x.height + 2 * margin
    shift = (margin, margin)

    base_mask = Image.new("L", (W2, H2), 0)
    dot_mask = Image.new("L", (W2, H2), 0)
    draw_base = ImageDraw.Draw(base_mask)
    draw_dots = ImageDraw.Draw(dot_mask)

    for comp in components:
        contour = moore_contour(comp)
        if len(contour) < 8:
            continue
        pts = resample_closed(contour, 1.5 * scale)
        if len(pts) < 8:
            continue
        normals, cum = _contour_frame(pts, comp, scale)
        if len(normals) < 8:
            continue
        total = cum[-1]
        if total <= 0:
            continue
        n = len(pts)

        # White sticker base: overlapping circles along the contour.  The
        # radius is modulated by a low-frequency sine so the edge is wavy.
        for i, (x, y) in enumerate(pts):
            phase = 2.0 * math.pi * cum[i] / max(wobble_wavelength * scale, 1.0)
            radius = (border_pad + wobble_amp * math.sin(phase)) * scale
            cx = x + shift[0]
            cy = y + shift[1]
            draw_base.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=255)

        # Dotted or dashed outline just outside the white base.
        if outline_style == "dashed":
            dash_step = dash_length + dash_gap
            count = max(1, int(total / (dash_step * scale)))
            for k in range(count):
                s0 = k * dash_step * scale
                s1 = s0 + dash_length * scale
                # Sample the offset path for this dash.
                dash_pts: List[Tuple[float, float]] = []
                steps = max(2, int(dash_length / 2))
                for j in range(steps + 1):
                    s = s0 + (s1 - s0) * j / steps
                    if s > total:
                        s = total
                    # Locate the contour segment at arc length s.
                    idx = 0
                    while idx < n - 1 and cum[idx + 1] < s:
                        idx += 1
                    seg_len = cum[idx + 1] - cum[idx]
                    r = (s - cum[idx]) / seg_len if seg_len > 0 else 0.0
                    px = pts[idx][0] * (1.0 - r) + pts[idx + 1][0] * r
                    py = pts[idx][1] * (1.0 - r) + pts[idx + 1][1] * r
                    nx, ny = normals[idx]
                    phase = 2.0 * math.pi * s / max(wobble_wavelength * scale, 1.0)
                    off = (border_pad + outline_offset + wobble_amp * math.sin(phase)) * scale
                    dash_pts.append((px + nx * off + shift[0], py + ny * off + shift[1]))
                if len(dash_pts) >= 2:
                    draw_dots.line(
                        dash_pts,
                        fill=255,
                        width=max(1, int(round(dash_width * scale))),
                        joint="curve",
                    )
                    radius = max(1, int(round(dash_width * scale / 2.0)))
                    for cx, cy in (dash_pts[0], dash_pts[-1]):
                        draw_dots.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=255)
        else:
            spacing = max(0.1, dot_gap * scale)
            count = max(4, int(round(total / spacing)))
            for k in range(count):
                s = (k + 0.5) * total / count
                idx = 0
                while idx < n - 1 and cum[idx + 1] < s:
                    idx += 1
                seg_len = cum[idx + 1] - cum[idx]
                r = (s - cum[idx]) / seg_len if seg_len > 0 else 0.0
                px = pts[idx][0] * (1.0 - r) + pts[idx + 1][0] * r
                py = pts[idx][1] * (1.0 - r) + pts[idx + 1][1] * r
                nx, ny = normals[idx]
                phase = 2.0 * math.pi * s / max(wobble_wavelength * scale, 1.0)
                off = (border_pad + outline_offset + wobble_amp * math.sin(phase)) * scale
                cx = px + nx * off + shift[0]
                cy = py + ny * off + shift[1]
                rr = (dot_size / 2.0) * scale
                draw_dots.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=255)

    union_alpha = Image.fromarray(
        np.maximum(np.array(base_mask), np.array(dot_mask)), mode="L"
    )

    # Shadow layer from the union of the white base and the dot/dash mask.
    shadow_layer = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    shadow_fill = Image.new("RGBA", (W2, H2), shadow_color + (255,))
    shadow_fill.putalpha(union_alpha.point(lambda v: int(v * shadow_opacity)))
    shadow_layer.alpha_composite(shadow_fill)
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(shadow_blur * scale))
    offset = (int(round(shadow_offset[0] * scale)), int(round(shadow_offset[1] * scale)))

    result = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    result.alpha_composite(shadow_layer, offset)

    white_base = Image.new("RGBA", (W2, H2), white + (255,))
    white_base.putalpha(base_mask)
    result.alpha_composite(white_base)

    result.alpha_composite(food_2x, shift)

    white_dots = Image.new("RGBA", (W2, H2), white + (255,))
    white_dots.putalpha(dot_mask)
    result.alpha_composite(white_dots)

    visible_bbox = union_alpha.getbbox()
    food_bbox_2x = food_2x.getchannel("A").getbbox()
    if visible_bbox is None:
        visible_bbox = (shift[0], shift[1], shift[0] + food_2x.width, shift[1] + food_2x.height)
    if food_bbox_2x is not None:
        food_bbox_2x = (
            food_bbox_2x[0] + shift[0],
            food_bbox_2x[1] + shift[1],
            food_bbox_2x[2] + shift[0],
            food_bbox_2x[3] + shift[1],
        )
    else:
        food_bbox_2x = (shift[0], shift[1], shift[0] + food_2x.width, shift[1] + food_2x.height)

    if scale > 1:
        result = result.resize((W2 // scale, H2 // scale), Image.LANCZOS)

    def scale_box(box: Tuple[int, int, int, int]) -> Tuple[int, int, int, int]:
        return (
            int(math.floor(box[0] / scale)),
            int(math.floor(box[1] / scale)),
            int(math.ceil(box[2] / scale)),
            int(math.ceil(box[3] / scale)),
        )

    return {
        "image": result,
        "visible_bbox": scale_box(visible_bbox),
        "food_bbox": scale_box(food_bbox_2x),
        "scale": scale,
    }


# ---------------------------------------------------------------------------
# Paper background
# ---------------------------------------------------------------------------


def make_paper(width: int, height: int, style: Dict[str, Any]) -> Image.Image:
    canvas_cfg = style["canvas"]
    rng = np.random.default_rng(int(canvas_cfg.get("seed", 20261223)))
    base = np.array(hex_to_rgb(canvas_cfg["background"]), dtype=np.float32)
    paper = np.ones((height, width, 3), dtype=np.float32) * base

    # Fine grain.
    grain_strength = float(canvas_cfg.get("paper_texture", 0.35)) * 3.2
    if grain_strength > 0:
        grain = rng.normal(0.0, grain_strength, (height, width, 1)).astype(np.float32)
        paper += grain

    # Soft mottling at low resolution.
    if grain_strength > 0 and width > 16 and height > 16:
        low_w = max(4, width // 8)
        low_h = max(4, height // 8)
        low = rng.normal(0.0, 2.0, (low_h, low_w, 1)).astype(np.float32)
        low_img = Image.fromarray(low[..., 0], mode="F").resize((width, height), Image.BICUBIC)
        low_arr = np.array(low_img, dtype=np.float32)
        paper += (low_arr - float(low_arr.mean()))[..., None] * 0.45

    paper = np.clip(paper, 0, 255).astype(np.uint8)
    result = Image.fromarray(paper, mode="RGB").convert("RGBA")

    # Subtle fibres.
    fiber_strength = float(canvas_cfg.get("paper_fibers", 0.18))
    if fiber_strength > 0:
        fibers = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        fd = ImageDraw.Draw(fibers)
        count = int(width * height / 9000 * fiber_strength)
        for _ in range(count):
            x = rng.integers(0, width)
            y = rng.integers(0, height)
            length = int(rng.integers(8, 58))
            angle = rng.uniform(0, math.pi)
            dx = int(math.cos(angle) * length)
            dy = int(math.sin(angle) * length * 0.35)
            light = rng.random() < 0.55
            color = (255, 252, 244) if light else (228, 218, 204)
            alpha = int(rng.integers(4, 16))
            fd.line((x, y, x + dx, y + dy), fill=color + (alpha,), width=1)
        result = Image.alpha_composite(result, fibers)

    # Faint horizontal dashed rules.
    line_gap = int(canvas_cfg.get("horizontal_line_gap", 190))
    line_alpha = float(canvas_cfg.get("horizontal_line_alpha", 0.35))
    if line_gap > 0 and line_alpha > 0:
        lines = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lines)
        line_color = hex_to_rgb(canvas_cfg.get("horizontal_line_color", "#E8DFD2"))
        dash, gap = 7, 7
        for y in range(150, height, line_gap):
            x = 0
            while x < width:
                ld.line((x, y, min(x + dash, width), y), fill=line_color + (int(255 * line_alpha),), width=1)
                x += dash + gap
        result = Image.alpha_composite(result, lines)

    return result


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------


def draw_header(
    canvas: Image.Image,
    style: Dict[str, Any],
    data: Dict[str, Any],
    font_path: Path,
    brand_font_path: Path,
) -> None:
    draw = ImageDraw.Draw(canvas)
    cfg = style["header"]
    colors = style["colors"]
    margin_x = int(cfg["margin_x"])
    top = int(cfg["top"])
    text_color = colors["text"]
    text_light = colors["text_light"]
    text_soft = colors["text_soft"]

    date_text = format_date(data.get("date", ""))
    date_size = int(cfg["date_size"])
    date_label_size = int(cfg["date_label_size"])
    if date_text:
        f_date = font_for(font_path, date_size)
        draw.text((margin_x, top), date_text, font=f_date, fill=text_color, anchor="la")
        date_w = text_width(draw, date_text, f_date)
        f_label = font_for(font_path, date_label_size)
        label = "热量"
        draw.text(
            (margin_x + date_w + int(cfg["date_label_gap"]), top + date_size - date_label_size),
            label,
            font=f_label,
            fill=text_light,
            anchor="la",
        )

    total = data.get("total_kcal")
    target = data.get("target_kcal")
    if total is not None:
        total_size = int(cfg["total_size"])
        target_size = int(cfg["target_size"])
        kcal_size = int(cfg["kcal_size"])
        f_total = font_for(font_path, total_size)
        f_target = font_for(font_path, target_size)
        f_kcal = font_for(font_path, kcal_size)
        ascent, _ = f_total.getmetrics()
        baseline = top + date_size + int(cfg["total_gap"]) + ascent
        x = margin_x
        total_text = str(total)
        draw.text((x, baseline), total_text, font=f_total, fill=text_color, anchor="ls")
        x += text_width(draw, total_text, f_total)
        if target is not None and str(target) != "":
            draw.text((x + 8, baseline), "/", font=f_target, fill=text_soft, anchor="ls")
            x += 8 + text_width(draw, "/", f_target) + 8
            target_text = str(target)
            draw.text((x, baseline), target_text, font=f_target, fill=text_soft, anchor="ls")
            x += text_width(draw, target_text, f_target)
        draw.text((x + 8, baseline), "kcal", font=f_kcal, fill=text_light, anchor="ls")

    # Top-right brand / label pill.
    right = int(style["canvas"]["width"]) - margin_x
    brand = str(data.get("brand", "nosh") or "").strip()
    brand_show = bool(style.get("brand", {}).get("show", True))
    brand_size = int(cfg["brand_size"])
    if brand and brand_show:
        f_brand = font_for(brand_font_path, brand_size)
        draw.text((right, top), brand, font=f_brand, fill=text_color, anchor="ra")
        pill_top = top + brand_size + int(cfg["brand_gap"])
    else:
        pill_top = top

    label_text = str(data.get("label", "小吃家日记") or "").strip()
    if label_text and bool(style.get("label", {}).get("show", True)):
        f_pill = font_for(font_path, int(cfg["pill_font_size"]))
        pill_h = int(cfg["pill_height"])
        padding_x = int(cfg["pill_padding_x"])
        text_w = text_width(draw, label_text, f_pill)
        smiley_w = 34
        gap = 12
        pill_w = padding_x * 2 + smiley_w + gap + text_w
        x1 = right
        x0 = x1 - pill_w
        y0 = pill_top
        y1 = y0 + pill_h
        draw.rounded_rectangle(
            (x0, y0, x1, y1),
            radius=int(cfg["pill_radius"]),
            fill=colors["pill_bg"],
        )
        # Simple smiley: two eyes and a small smile.
        cx = x0 + padding_x + 12
        cy = y0 + pill_h / 2
        eye_r = 3
        draw.ellipse((cx - 11, cy - 10, cx - 11 + eye_r * 2, cy - 10 + eye_r * 2), fill=text_light)
        draw.ellipse((cx + 4, cy - 10, cx + 4 + eye_r * 2, cy - 10 + eye_r * 2), fill=text_light)
        draw.arc((cx - 10, cy - 7, cx + 12, cy + 13), start=20, end=160, fill=text_light, width=2)
        draw.text(
            (x0 + padding_x + smiley_w + gap, cy),
            label_text,
            font=f_pill,
            fill=text_color,
            anchor="lm",
        )


# ---------------------------------------------------------------------------
# Left dots
# ---------------------------------------------------------------------------


def draw_left_dots(canvas: Image.Image, style: Dict[str, Any]) -> None:
    draw = ImageDraw.Draw(canvas)
    cfg = style["layout"]
    colors = style["colors"]
    x = int(cfg["left_dots_x"])
    y = int(cfg["left_dot_start_y"])
    gap = int(cfg["left_dot_gap"])
    radius = int(cfg["left_dot_radius"])
    outline_w = int(cfg["left_dot_outline_width"])
    end_margin = int(cfg.get("left_dot_end_margin", 80))
    height = canvas.height
    idx = 1
    while y <= height - end_margin:
        draw.ellipse(
            (x - radius, y - radius, x + radius, y + radius),
            outline=colors["left_dot"],
            width=outline_w,
        )
        if bool(cfg.get("show_dot_numbers", False)):
            f = font_for(Path(style["_font_path"]), 12)
            draw.text((x, y), str(idx), font=f, fill=colors["left_dot"], anchor="mm")
        y += gap
        idx += 1


# ---------------------------------------------------------------------------
# Kcal tag
# ---------------------------------------------------------------------------


def draw_kcal_tag(
    canvas: Image.Image,
    text: str,
    right: int,
    top: int,
    style: Dict[str, Any],
    font_path: Path,
) -> None:
    """Draw the floating kcal tag with a small speech-bubble tail.

    ``right`` and ``top`` refer to the outer edge of the tag (including its
    white border).  The tail points left, matching the NOSH reference card.
    """
    cfg = style["kcal_tag"]
    colors = style["colors"]
    draw = ImageDraw.Draw(canvas)
    f = font_for(font_path, int(cfg["font_size"]))
    text_w = text_width(draw, text, f)
    bbox = draw.textbbox((0, 0), text, font=f)
    text_h = bbox[3] - bbox[1]
    padding_x = int(cfg["padding_x"])
    padding_y = int(cfg["padding_y"])
    body_w = text_w + padding_x * 2
    body_h = text_h + padding_y * 2
    radius = int(cfg["radius"])
    border = int(cfg["border_width"])
    tail = bool(cfg.get("tail", True))
    tail_len = 16 if tail else 0
    total_w = body_w + tail_len

    shadow_opacity = float(cfg["shadow_opacity"])
    shadow_blur = float(cfg["shadow_blur"])
    shadow_offset = cfg["shadow_offset"]
    shadow_margin = int(shadow_blur * 2 + max(abs(shadow_offset[0]), abs(shadow_offset[1])) + 8)
    margin = border + shadow_margin

    mask_w = total_w + 2 * margin
    mask_h = body_h + 2 * margin
    shape_mask = Image.new("L", (mask_w, mask_h), 0)
    sd = ImageDraw.Draw(shape_mask)
    bx0 = margin + tail_len
    by0 = margin
    bx1 = bx0 + body_w
    by1 = by0 + body_h
    sd.rounded_rectangle((bx0, by0, bx1, by1), radius=radius, fill=255)
    if tail:
        ty0 = by0 + body_h * 0.40
        ty1 = by0 + body_h * 0.74
        tip = (margin, by0 + body_h * 0.57)
        sd.polygon([(bx0 + 2, ty0), tip, (bx0 + 2, ty1)], fill=255)

    border_mask = shape_mask.filter(ImageFilter.MaxFilter(2 * border + 1)) if border > 0 else shape_mask

    # Position the outer white border's right/top exactly at (right, top).
    origin_x = right - (margin + total_w + border)
    origin_y = top - (margin - border)

    if shadow_opacity > 0:
        shadow_layer = Image.new("RGBA", (mask_w, mask_h), (0, 0, 0, 0))
        shadow_fill = Image.new("RGBA", (mask_w, mask_h), hex_to_rgb(colors["shadow"]) + (255,))
        shadow_fill.putalpha(border_mask.point(lambda v: int(v * shadow_opacity)))
        shadow_layer.alpha_composite(shadow_fill)
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(shadow_blur))
        canvas.alpha_composite(
            shadow_layer,
            (
                origin_x + int(shadow_offset[0]),
                origin_y + int(shadow_offset[1]),
            ),
        )

    border_layer = Image.new("RGBA", (mask_w, mask_h), hex_to_rgb(colors["kcal_tag_border"]) + (255,))
    border_layer.putalpha(border_mask)
    canvas.alpha_composite(border_layer, (origin_x, origin_y))

    face_layer = Image.new("RGBA", (mask_w, mask_h), hex_to_rgb(colors["kcal_tag_bg"]) + (255,))
    face_layer.putalpha(shape_mask)
    canvas.alpha_composite(face_layer, (origin_x, origin_y))

    # Text is centered in the rounded body (excluding the tail).
    body_cx = origin_x + margin + tail_len + body_w / 2.0
    body_cy = origin_y + margin + body_h / 2.0
    draw.text(
        (body_cx, body_cy - bbox[1] / 2.0),
        text,
        font=f,
        fill=colors["text"],
        anchor="mm",
    )

# ---------------------------------------------------------------------------
# Main layout / render
# ---------------------------------------------------------------------------


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Render a NOSH-style food diary card.")
    parser.add_argument("--manifest", required=True, help="Diary manifest JSON path.")
    parser.add_argument("--output", help="Output image path. Default: output/diary/nosh_<date>.png")
    parser.add_argument("--style", help="Style config JSON path. Default: config/nosh_style.json")
    parser.add_argument("--font", help="Override the Chinese font path.")
    parser.add_argument("--width", type=int, help="Override canvas width.")
    parser.add_argument("--height", help="Override canvas height (integer or 'auto').")
    parser.add_argument("--outline-style", choices=["dotted", "dashed"], help="Sticker outline style.")
    parser.add_argument("--dot-size", type=float, help="Dot diameter in px.")
    parser.add_argument("--dot-gap", type=float, help="Center-to-center dot spacing in px.")
    parser.add_argument("--dash-width", type=float, help="Dash thickness in px.")
    parser.add_argument("--dash-length", type=float, help="Dash length in px.")
    parser.add_argument("--dash-gap", type=float, help="Gap between dashes in px.")
    parser.add_argument("--border-pad", type=float, help="White sticker border width in px.")
    parser.add_argument("--outline-offset", type=float, help="Distance from border to outline in px.")
    parser.add_argument("--wobble-amplitude", type=float, help="Wavy edge amplitude in px.")
    parser.add_argument("--wobble-wavelength", type=float, help="Wavy edge wavelength in px.")
    parser.add_argument("--no-auto-cutout", action="store_true", help="Do not try to key out flat backgrounds.")
    parser.add_argument("--debug", action="store_true", help="Print layout boxes.")
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parent.parent
    manifest_path = Path(args.manifest).expanduser().resolve()
    manifest = load_json(manifest_path)
    manifest_dir = manifest_path.parent

    style_path = Path(args.style).expanduser().resolve() if args.style else root / "config" / "nosh_style.json"
    style_override = load_json(style_path) if style_path.exists() else {}
    style = deep_merge(DEFAULTS, style_override)

    if args.width:
        style["canvas"]["width"] = args.width
    if args.height:
        style["canvas"]["height"] = int(args.height) if args.height != "auto" else "auto"
    for key in (
        "outline_style",
        "dot_size",
        "dot_gap",
        "dash_width",
        "dash_length",
        "dash_gap",
        "border_pad",
        "outline_offset",
        "wobble_amplitude",
        "wobble_wavelength",
    ):
        val = getattr(args, key)
        if val is not None:
            target = "style" if key == "outline_style" else key
            style["sticker"][target] = val
    if args.no_auto_cutout:
        style["auto_cutout"] = False

    font_path = find_font(style, root, args.font)
    style["_font_path"] = str(font_path)
    brand_cfg = style.get("brand", {})
    brand_font_value = brand_cfg.get("font_path")
    if brand_font_value:
        brand_font_path = resolve_relative(root, brand_font_value)
        if not brand_font_path.exists():
            brand_font_path = font_path
    else:
        brand_font_path = font_path

    width = int(style["canvas"]["width"])
    column_width = int(style["layout"]["column_width"])
    max_sticker_height = int(style["layout"]["max_sticker_height"])

    foods = manifest.get("foods") or []
    if not foods:
        raise SystemExit("manifest 里没有 foods。")

    # Prepare every food sticker once.
    sticker_cfg = style["sticker"]
    vis_margin = (
        float(sticker_cfg["border_pad"])
        + float(sticker_cfg["outline_offset"])
        + max(float(sticker_cfg["dot_size"]), float(sticker_cfg["dash_width"])) / 2.0
        + float(sticker_cfg["wobble_amplitude"])
        + 8.0
    )
    food_max_w = max(40, int(column_width - 2 * vis_margin))
    food_max_h = max(40, int(max_sticker_height - 2 * vis_margin))
    prepared: List[Dict[str, Any]] = []
    for idx, item in enumerate(foods):
        image_value = item.get("image")
        if not image_value:
            raise SystemExit(f"foods[{idx}] 缺少 image。")
        image_path = resolve_relative(manifest_dir, str(image_value))
        if not image_path.exists():
            # Also try relative to repo root.
            alt = resolve_relative(root, str(image_value))
            if alt.exists():
                image_path = alt
            else:
                raise FileNotFoundError(f"找不到食物图片：{image_value}")
        food = load_food(
            image_path,
            auto_cutout=bool(style.get("auto_cutout", True)),
            tolerance=int(style.get("auto_cutout_tolerance", 36)),
        )
        scale = min(food_max_w / food.width, food_max_h / food.height, 4.0)
        food = food.resize(
            (max(1, int(round(food.width * scale))), max(1, int(round(food.height * scale)))),
            Image.LANCZOS,
        )
        sticker = build_sticker(food, style, style["colors"])
        vis = sticker["visible_bbox"]
        vis_w = vis[2] - vis[0]
        vis_h = vis[3] - vis[1]
        # If the conservative estimate is still slightly large, shrink once.
        if (vis_w > column_width or vis_h > max_sticker_height) and scale > 0.35:
            shrink = min(column_width / max(vis_w, 1), max_sticker_height / max(vis_h, 1)) * 0.98
            food = food.resize(
                (max(1, int(round(food.width * shrink))), max(1, int(round(food.height * shrink)))),
                Image.LANCZOS,
            )
            sticker = build_sticker(food, style, style["colors"])
            vis = sticker["visible_bbox"]
            vis_w = vis[2] - vis[0]
            vis_h = vis[3] - vis[1]
        name_lines, name_font, name_size, name_height = fit_name(
            ImageDraw.Draw(Image.new("RGB", (10, 10))),
            str(item.get("name", "")),
            font_path,
            int(style["layout"]["name_size"]),
            int(style["layout"]["name_size"]) - 12,
            column_width,
            int(style["layout"]["name_line_height"]),
            int(style["font"].get("index", 0)),
        )
        prepared.append(
            {
                "index": idx,
                "item": item,
                "sticker": sticker,
                "visible_w": vis_w,
                "visible_h": vis_h,
                "name_lines": name_lines,
                "name_font": name_font,
                "name_size": name_size,
                "name_height": name_height,
                "column": item.get("column"),
            }
        )

    # Assign columns.  If no explicit column is given, alternate left/right
    # (the reference card reads left, right, left, right...).
    next_auto = 0
    for entry in prepared:
        column = entry.get("column")
        if column not in ("left", "right"):
            column = "left" if next_auto % 2 == 0 else "right"
            next_auto += 1
        entry["column"] = column

    # Stack the two columns.
    content_top = int(style["layout"]["content_top"])
    row_gap = int(style["layout"]["row_gap"])
    name_gap = int(style["layout"]["name_gap"])
    centers = {
        "left": int(style["layout"]["left_column_center"]),
        "right": int(style["layout"]["right_column_center"]),
    }
    starts = {
        "left": content_top,
        "right": content_top + int(style["layout"].get("right_column_stagger", 0)),
    }
    cursors = dict(starts)
    for entry in prepared:
        column = entry["column"]
        center = centers[column]
        entry["x"] = center - entry["visible_w"] / 2.0
        y_offset = float(entry["item"].get("y_offset", 0) or 0)
        entry["y"] = float(cursors[column]) + y_offset
        entry["center"] = center
        entry["name_y"] = entry["y"] + entry["visible_h"] + name_gap
        cursors[column] = entry["name_y"] + entry["name_height"] + row_gap

    content_bottom = max(cursors.values()) - row_gap
    min_height = int(style["canvas"].get("min_height", 1707))
    bottom_margin = int(style["canvas"].get("bottom_margin", 80))
    height = int(style["canvas"].get("height", "auto") if style["canvas"].get("height", "auto") != "auto" else max(min_height, content_bottom + bottom_margin))
    width = int(style["canvas"]["width"])

    # Draw.
    canvas = make_paper(width, height, style)
    draw_header(canvas, style, manifest, font_path, brand_font_path)
    draw_left_dots(canvas, style)
    draw = ImageDraw.Draw(canvas)

    for entry in prepared:
        sticker = entry["sticker"]
        vis = sticker["visible_bbox"]
        vis_w = entry["visible_w"]
        vis_h = entry["visible_h"]
        x = entry["x"]
        y = entry["y"]
        # Paste the sticker so its visible content top-left lands at (x, y).
        paste_x = int(round(x - vis[0]))
        paste_y = int(round(y - vis[1]))
        canvas.alpha_composite(sticker["image"], (paste_x, paste_y))

        # Kcal tag, floating at the top-right of the food itself.
        food_bbox = sticker["food_bbox"]
        food_right = x + (food_bbox[2] - vis[0])
        food_top = y + (food_bbox[1] - vis[1])
        kcal_text = str(entry["item"].get("kcal", "")).strip()
        if kcal_text:
            tag_text = str(style["kcal_tag"].get("format", "{kcal}kcal")).format(kcal=kcal_text)
            draw_kcal_tag(
                canvas,
                tag_text,
                right=int(round(food_right - 4)),
                top=int(round(food_top + max(16, (food_bbox[3] - food_bbox[1]) * 0.18))),
                style=style,
                font_path=font_path,
            )

        # Headline name, centered under the sticker.
        name_font = entry["name_font"]
        line_height = int(style["layout"]["name_line_height"])
        for line_idx, line in enumerate(entry["name_lines"]):
            draw.text(
                (entry["center"], entry["name_y"] + line_idx * line_height),
                line,
                font=name_font,
                fill=style["colors"]["text"],
                anchor="ma",
            )

    output_path = Path(args.output).expanduser() if args.output else (
        Path.cwd() / "output" / "diary" / f"nosh_{re.sub(r'[^0-9A-Za-z]+', '-', str(manifest.get('date', 'diary'))).strip('-')}.png"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.suffix.lower() in (".jpg", ".jpeg"):
        canvas.convert("RGB").save(output_path, quality=95)
    else:
        canvas.save(output_path)

    if args.debug:
        print("canvas", width, height)
        print("font", font_path)
        for entry in prepared:
            print(
                entry["index"],
                entry["item"].get("name"),
                entry["column"],
                "x=%.1f y=%.1f" % (entry["x"], entry["y"]),
                "visible=%dx%d" % (entry["visible_w"], entry["visible_h"]),
                "name_h=%d" % entry["name_height"],
            )
    print(f"saved {output_path} ({width}x{height})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
