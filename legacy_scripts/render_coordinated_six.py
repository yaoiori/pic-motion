# -*- coding: utf-8 -*-
"""
07 协调六版：保留已认可的轨道块影环绕扫光后，为 01 游丝方向和 03 景深散景方向各重做三版。
统一原则：块面、扫光、游丝/散景共用主方向与时间波；60fps、2x 超采样、浮点轨迹、子像素块面。
8 秒 / 1280x720 / HEVC hvc1 / 无音轨。
"""
from __future__ import annotations

import argparse
import ctypes
import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SRC = Path(r"J:\壁纸大全\wallpaper effects\微信图片_20241011190735_clear.png")
ROOT = Path(r"D:\静图变动图\候选重做-07协调六版-20261226")
VIDEO_ROOT = ROOT / "videos" / "07-多效串联综合融合"
QA_ROOT = ROOT / "制作设计" / "qa"
LOG_ROOT = ROOT / "logs"
for p in (VIDEO_ROOT, QA_ROOT, LOG_ROOT):
    p.mkdir(parents=True, exist_ok=True)

W, H = 1280, 720
FPS = 60
DURATION = 8.0
FRAMES = int(round(FPS * DURATION))
SS = 2
NO_WINDOW_FLAGS = 0x08000000 | 0x00000200


def suppress_error_dialogs():
    if sys.platform != "win32":
        return
    try:
        mode = 0x0001 | 0x0002 | 0x8000
        ctypes.windll.kernel32.SetErrorMode(mode)
    except Exception:
        pass


suppress_error_dialogs()

VARIANTS = [
    {
        "key": "wisp-unison-wave",
        "folder": "01-游丝同轨收束-同向波",
        "title": "游丝同轨收束",
        "seed": 5101,
        "family": "wisp",
        "cfg": {
            "tile_mode": "unison", "block_opacity": 0.96,
            "wisp_count": 10, "wisp_spread": 145, "wisp_wobble": 8,
            "wisp_curve": 0.0, "wisp_width": 0.90, "wisp_alpha": 0.56,
            "wisp_trail": 22, "wisp_guide": 6, "wisp_blur": 0.80,
            "wisp_seg_min": 0.34, "wisp_seg_max": 0.62,
            "sweep_wide": 0.22, "sweep_mid": 0.085, "sweep_core": 0.020, "sweep_gain": 0.88,
            "parallax_zoom": 0.0, "parallax_dx": 0.0, "parallax_dy": 0.0,
            "composite_gain": 1.10,
        },
    },
    {
        "key": "wisp-arc-ribbon",
        "folder": "02-游丝弧带层次-弧轨",
        "title": "游丝弧带层次",
        "seed": 5202,
        "family": "wisp",
        "cfg": {
            "tile_mode": "arc", "block_opacity": 0.94,
            "wisp_count": 8, "wisp_spread": 175, "wisp_wobble": 12,
            "wisp_curve": 145.0, "wisp_width": 1.18, "wisp_alpha": 0.62,
            "wisp_trail": 34, "wisp_guide": 8, "wisp_blur": 1.10,
            "wisp_seg_min": 0.42, "wisp_seg_max": 0.72,
            "sweep_wide": 0.235, "sweep_mid": 0.080, "sweep_core": 0.019, "sweep_gain": 0.90,
            "parallax_zoom": 0.0, "parallax_dx": 0.0, "parallax_dy": 0.0,
            "composite_gain": 1.12,
        },
    },
    {
        "key": "wisp-block-tail",
        "folder": "03-块面拖尾游丝-光尾",
        "title": "块面拖尾游丝",
        "seed": 5303,
        "family": "wisp",
        "cfg": {
            "tile_mode": "tail", "block_opacity": 0.98,
            "wisp_count": 7, "wisp_spread": 110, "wisp_wobble": 5,
            "wisp_curve": 0.0, "wisp_width": 0.78, "wisp_alpha": 0.50,
            "wisp_trail": 14, "wisp_guide": 4, "wisp_blur": 0.70,
            "wisp_seg_min": 0.22, "wisp_seg_max": 0.42,
            "sweep_wide": 0.20, "sweep_mid": 0.070, "sweep_core": 0.018, "sweep_gain": 0.96,
            "parallax_zoom": 0.0, "parallax_dx": 0.0, "parallax_dy": 0.0,
            "composite_gain": 1.14,
            "ghosts": ((0.060, 0.14), (0.030, 0.21)),
        },
    },
    {
        "key": "bokeh-depth-align",
        "folder": "04-散景同深漂移-同向",
        "title": "散景同深漂移",
        "seed": 5404,
        "family": "bokeh",
        "cfg": {
            "tile_mode": "depth-align", "block_opacity": 0.94,
            "bokeh_count": 18, "bokeh_spread": 165, "bokeh_wobble": 7,
            "bokeh_rmin": 4.5, "bokeh_rmax": 10.0, "bokeh_alpha": 0.95,
            "bokeh_blur": 0.50, "bokeh_layers": 1, "bokeh_ghosts": 8,
            "sweep_wide": 0.245, "sweep_mid": 0.090, "sweep_core": 0.021, "sweep_gain": 0.84,
            "parallax_zoom": 0.012, "parallax_dx": 0.006, "parallax_dy": -0.003,
            "composite_gain": 1.06,
        },
    },
    {
        "key": "bokeh-layer-band",
        "folder": "05-散景三层光带-景深",
        "title": "散景三层光带",
        "seed": 5505,
        "family": "bokeh",
        "cfg": {
            "tile_mode": "layer-band", "block_opacity": 0.92,
            "bokeh_count": 24, "bokeh_spread": 230, "bokeh_wobble": 10,
            "bokeh_rmin": 5.0, "bokeh_rmax": 12.0, "bokeh_alpha": 1.00,
            "bokeh_blur": 0.70, "bokeh_layers": 3, "bokeh_ghosts": 8,
            "sweep_wide": 0.230, "sweep_mid": 0.082, "sweep_core": 0.019, "sweep_gain": 0.88,
            "parallax_zoom": 0.016, "parallax_dx": 0.008, "parallax_dy": -0.004,
            "composite_gain": 1.08,
        },
    },
    {
        "key": "bokeh-soft-mist",
        "folder": "06-柔雾散景低幅-柔光",
        "title": "柔雾散景低幅",
        "seed": 5606,
        "family": "bokeh",
        "cfg": {
            "tile_mode": "soft-mist", "block_opacity": 0.82,
            "bokeh_count": 22, "bokeh_spread": 210, "bokeh_wobble": 6,
            "bokeh_rmin": 7.0, "bokeh_rmax": 17.0, "bokeh_alpha": 0.82,
            "bokeh_blur": 1.50, "bokeh_layers": 2, "bokeh_ghosts": 9,
            "sweep_wide": 0.285, "sweep_mid": 0.105, "sweep_core": 0.024, "sweep_gain": 0.76,
            "parallax_zoom": 0.008, "parallax_dx": 0.004, "parallax_dy": -0.002,
            "composite_gain": 1.04,
        },
    },
]


# ----------------------------- 基础工具 -----------------------------

def clamp01(x):
    return max(0.0, min(1.0, float(x)))


def smooth(x):
    x = clamp01(x)
    return x * x * (3.0 - 2.0 * x)


def smoother(x):
    x = clamp01(x)
    return x * x * x * (x * (x * 6 - 15) + 10)


def timeline(t):
    """所有运动都使用浮点进度；首尾包络平滑，避免突发出现/消失。"""
    u = clamp01((t - 0.65) / 6.35)
    env_in = smooth((t - 0.55) / 0.50)
    env_out = 1.0 - smooth((t - 6.85) / 0.75)
    env = env_in * env_out
    final_mix = smooth((t - 7.72) / 0.28)
    return u, env, final_mix


def ellipse_point(cx, cy, rx, ry, theta, rot=0.0):
    x = math.cos(theta) * rx
    y = math.sin(theta) * ry
    cr, sr = math.cos(rot), math.sin(rot)
    return cx + x * cr - y * sr, cy + x * sr + y * cr


def bezier2(p0, p1, p2, u):
    q = 1.0 - u
    return (
        q * q * p0[0] + 2 * q * u * p1[0] + u * u * p2[0],
        q * q * p0[1] + 2 * q * u * p1[1] + u * u * p2[1],
    )


BASE_PIL = Image.open(SRC).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
BASE_RGB = np.asarray(BASE_PIL).astype(np.float32)

_yy, _xx = np.mgrid[0:H, 0:W]
_u, _v = _xx / W, _yy / H
_r = np.sqrt(((_u - 0.50) * W / H) ** 2 + (_v - 0.50) ** 2)
_dark = np.clip((_r - 0.58) / 0.46, 0, 1)
VIGNETTE = np.stack(
    [1 - _dark * 0.13, 1 - _dark * 0.13, 1 - _dark * 0.10], axis=-1
).astype(np.float32)
BASE_VIGNETTED = BASE_RGB * VIGNETTE

_dprot = ((_u - 0.43) / 0.205) ** 2 + ((_v - 0.45) / 0.355) ** 2
OUTSIDE_SUBJECT = np.clip((_dprot - 0.72) / 0.72, 0.0, 1.0).astype(np.float32)

# 扫光使用连续坐标场，避免粗线条光栅化抖动。
DIAG = _u + 0.55 * _v
SWEEP_PROTECT = (0.56 + 0.44 * OUTSIDE_SUBJECT).astype(np.float32)


def hidden_startupinfo():
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0
    return si


def run_hidden(cmd, capture=False, check=True):
    return subprocess.run(
        cmd,
        check=check,
        capture_output=capture,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=NO_WINDOW_FLAGS,
        startupinfo=hidden_startupinfo(),
        stdin=subprocess.DEVNULL,
    )


# ----------------------------- 块状层：子像素变换 -----------------------------

def feather_alpha(h, w, edge=2.2):
    yy, xx = np.mgrid[0:h, 0:w]
    dist = np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy)).astype(np.float32)
    return np.clip(dist / edge, 0.0, 1.0)


def build_tiles(seed, variant):
    cfg = variant.get("cfg", {})
    mode = cfg.get("tile_mode", "unison")
    rng = np.random.default_rng(seed)
    cols, rows = 8, 5
    cx, cy = W * 0.43, H * 0.45
    tiles = []
    diag = np.array([0.86, 0.51], dtype=np.float32)
    diag /= np.linalg.norm(diag)
    normal = np.array([-diag[1], diag[0]], dtype=np.float32)

    for row in range(rows):
        for col in range(cols):
            x0, x1 = int(col * W / cols), int((col + 1) * W / cols)
            y0, y1 = int(row * H / rows), int((row + 1) * H / rows)
            tcx, tcy = (x0 + x1) / 2, (y0 + y1) / 2
            norm = ((tcx / W - 0.43) / 0.205) ** 2 + ((tcy / H - 0.45) / 0.355) ** 2
            if norm < 1.18:
                continue

            vx, vy = tcx - cx, tcy - cy
            length = max(1.0, math.hypot(vx, vy))
            radial = np.array([vx / length, vy / length], dtype=np.float32)
            tangent = np.array([-radial[1], radial[0]], dtype=np.float32)
            projection = (tcx / W - 0.5) * diag[0] + (tcy / H - 0.5) * diag[1]
            wave = clamp01((projection + 0.78) / 1.56)

            if mode == "arc":
                dist = rng.uniform(125, 220)
                start = -diag * dist + normal * rng.uniform(-70, 70)
                control = start * 0.42 + normal * rng.uniform(115, 185)
                scale0 = 1.0
            elif mode == "tail":
                dist = rng.uniform(105, 190)
                start = -diag * dist + normal * rng.uniform(-26, 26)
                control = start * 0.58 + normal * rng.uniform(-18, 18)
                scale0 = 1.0
            elif mode == "depth-align":
                dist = rng.uniform(72, 142)
                start = -diag * dist + radial * rng.uniform(42, 102)
                control = start * 0.50 + radial * rng.uniform(18, 48) + normal * rng.uniform(-16, 16)
                scale0 = rng.uniform(1.012, 1.032)
            elif mode == "layer-band":
                dist = rng.uniform(82, 160)
                start = -diag * dist + radial * rng.uniform(50, 118) + normal * rng.uniform(-34, 34)
                control = start * 0.48 + radial * rng.uniform(22, 58) + normal * rng.uniform(-24, 24)
                scale0 = rng.uniform(1.018, 1.045)
            elif mode == "soft-mist":
                dist = rng.uniform(62, 122)
                start = -diag * dist * 0.82 + radial * rng.uniform(34, 82)
                control = start * 0.56 + radial * rng.uniform(14, 36)
                scale0 = rng.uniform(1.008, 1.024)
            else:  # unison
                dist = rng.uniform(125, 215)
                start = -diag * dist + normal * rng.uniform(-36, 36)
                control = start * 0.56 + normal * rng.uniform(-22, 22)
                scale0 = 1.0

            # 沿主方向形成轻微波次，避免所有块面同时随机起跳。
            delay = 0.015 + 0.095 * wave + rng.uniform(0.0, 0.045)
            dur = rng.uniform(0.62, 0.82)
            crop = BASE_RGB[y0:y1, x0:x1].astype(np.uint8)
            alpha = (feather_alpha(y1 - y0, x1 - x0) * 255).astype(np.uint8)
            rgba = np.dstack([crop, alpha])
            tiles.append(
                {
                    "box": (x0, y0, x1, y1),
                    "start": start,
                    "control": control,
                    "delay": delay,
                    "dur": dur,
                    "scale0": scale0,
                    "rgba": rgba,
                }
            )
    return tiles


def warp_tile(tile, dx, dy, scale):
    rgba = tile["rgba"]
    h, w = rgba.shape[:2]
    if abs(scale - 1.0) > 1e-5:
        mat = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), 0.0, scale)
    else:
        mat = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], dtype=np.float32)
    mat[0, 2] += dx
    mat[1, 2] += dy
    return cv2.warpAffine(
        rgba,
        mat,
        (w, h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0, 0),
    )


def render_blocks(base_pil, u, env, t, tiles, cfg):
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fade_in = smooth((t - 0.62) / 0.46)
    opacity = float(cfg.get("block_opacity", 1.0))
    ghosts = cfg.get("ghosts", ((0.045, 0.10), (0.022, 0.16), (0.0, 1.0)))
    for tile in tiles:
        p = smoother((u - tile["delay"]) / tile["dur"])
        if p <= 0.001:
            continue
        x0, y0, x1, y1 = tile["box"]

        # 两帧前的低透明残影 + 当前子像素块面，形成轻微运动模糊。
        for back, ghost_scale in ghosts:
            pg = max(0.0, p - back)
            if back > 0.0 and pg <= 0.001:
                continue
            ox, oy = bezier2(tile["start"], tile["control"], (0.0, 0.0), pg)
            scale = 1.0 + (tile["scale0"] - 1.0) * (1.0 - pg)
            ix = int(math.floor(x0 + ox))
            iy = int(math.floor(y0 + oy))
            fx = (x0 + ox) - ix
            fy = (y0 + oy) - iy
            warped = warp_tile(tile, fx, fy, scale)
            alpha_mul = env * fade_in * opacity * (0.88 + 0.12 * pg) * ghost_scale
            warped[..., 3] = np.clip(
                warped[..., 3].astype(np.float32) * alpha_mul, 0, 255
            ).astype(np.uint8)
            piece = Image.fromarray(warped, "RGBA")
            overlay.alpha_composite(piece, (ix, iy))
    return Image.alpha_composite(base_pil.convert("RGBA"), overlay).convert("RGB")


# ----------------------------- 连续扫光层 -----------------------------

def apply_sweep(arr, u, env, cfg):
    """叠加三层对角扫光；复用临时数组，避免每帧分配多张大图。"""
    center = -0.30 + 2.00 * u
    distance = DIAG - center
    band = np.zeros_like(DIAG, dtype=np.float32)
    temporary = np.empty_like(DIAG, dtype=np.float32)

    for width_key, amplitude in (
        ("sweep_wide", 17.0),
        ("sweep_mid", 25.0),
        ("sweep_core", 54.0),
    ):
        width = float(cfg.get(width_key, 0.20 if width_key == "sweep_wide" else 0.080 if width_key == "sweep_mid" else 0.019))
        np.square(distance, out=temporary)
        np.divide(temporary, width * width, out=temporary)
        np.negative(temporary, out=temporary)
        np.exp(temporary, out=temporary)
        np.multiply(temporary, amplitude, out=temporary)
        np.add(band, temporary, out=band)

    gain = float(env) * float(cfg.get("sweep_gain", 0.90))
    band *= SWEEP_PROTECT
    band *= gain
    color = np.array([0.78, 0.91, 1.00], dtype=np.float32)
    for channel in range(3):
        arr[..., channel] += band * color[channel]
    return arr


# ----------------------------- 2x 超采样光效 -----------------------------

def new_ss_layer():
    return Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))


def finish_ss_layer(layer):
    # 2x 超采样层缩小到输出画布时，INTER_AREA 是高质量下采样，且比 PIL LANCZOS 快。
    resized = cv2.resize(np.asarray(layer), (W, H), interpolation=cv2.INTER_AREA)
    return Image.fromarray(resized, "RGBA")


def glow_composite(arr, overlay, gain=1.16):
    fg = np.asarray(overlay)
    alpha = fg[..., 3].astype(np.float32) * (float(gain) / 255.0)
    alpha *= OUTSIDE_SUBJECT
    for channel in range(3):
        arr[..., channel] += fg[..., channel].astype(np.float32) * alpha
    return arr


def draw_trail(draw, pts, p, trail_len, color, width, alpha, head_radius=0.0, guide_alpha=0):
    if p <= 0 or len(pts) < 2:
        return
    if guide_alpha > 0:
        draw.line(
            pts,
            fill=(color[0], color[1], color[2], int(guide_alpha)),
            width=max(1, int(width * SS * 0.52)),
            joint="curve",
        )
    head = int(clamp01(p) * (len(pts) - 1))
    start = max(0, head - trail_len)
    if head <= start:
        return
    for j in range(start, head):
        k = (j - start) / max(1, head - start)
        aa = int(alpha * (k**1.65))
        ww = max(1, int(width * SS * (0.35 + 0.65 * k)))
        draw.line(
            [pts[j], pts[j + 1]],
            fill=(color[0], color[1], color[2], aa),
            width=ww,
        )
    if head_radius > 0:
        x, y = pts[head]
        r = head_radius * SS
        draw.ellipse(
            (x - r * 2.5, y - r * 2.5, x + r * 2.5, y + r * 2.5),
            fill=(color[0], color[1], color[2], int(alpha * 0.15)),
        )
        draw.ellipse(
            (x - r, y - r, x + r, y + r),
            fill=(255, 255, 255, int(alpha * 0.82)),
        )


def build_wisps(seed, cfg):
    rng = np.random.default_rng(seed)
    d = np.array([0.86, 0.51], dtype=np.float32)
    d /= np.linalg.norm(d)
    n = np.array([-d[1], d[0]], dtype=np.float32)
    center = np.array([W * 0.50, H * 0.50], dtype=np.float32)
    colors = [(150, 220, 255), (220, 245, 255), (196, 214, 255)]
    count = int(cfg.get("wisp_count", 9))
    spread = float(cfg.get("wisp_spread", 150))
    wobble_amp = float(cfg.get("wisp_wobble", 8))
    curve = float(cfg.get("wisp_curve", 0.0))
    width_scale = float(cfg.get("wisp_width", 0.8))
    alpha_scale = float(cfg.get("wisp_alpha", 0.58))
    trail_base = float(cfg.get("wisp_trail", 22))
    seg_min = float(cfg.get("wisp_seg_min", 0.34))
    seg_max = float(cfg.get("wisp_seg_max", 0.62))
    items = []
    for i in range(count):
        offset = rng.uniform(-spread, spread)
        phase = rng.uniform(0, math.tau)
        wobble = rng.uniform(wobble_amp * 0.55, wobble_amp * 1.35)
        q0 = rng.uniform(-0.18, 0.56)
        q1 = min(1.18, q0 + rng.uniform(seg_min, seg_max))
        pts = []
        for k in range(82):
            q = q0 + (q1 - q0) * k / 81
            qn = clamp01((q + 0.18) / 1.36)
            wave = math.sin(q * math.tau * 1.15 + phase) * wobble
            bow = curve * math.sin(math.pi * qn)
            p = center + d * (q * 1680.0 - 840.0) + n * (offset + wave + bow)
            pts.append((float(p[0] * SS), float(p[1] * SS)))
        depth = rng.uniform(0.55, 1.0)
        items.append(
            {
                "pts": pts,
                "delay": rng.uniform(0.0, 0.18),
                "dur": rng.uniform(0.72, 0.96),
                "width": (1.8 + 3.4 * depth) * width_scale,
                "alpha": int((135 + 110 * depth) * alpha_scale),
                "trail": int(trail_base + 24 * depth),
                "head": (2.0 + 2.4 * depth) * (0.82 + 0.18 * width_scale),
                "color": colors[i % len(colors)],
            }
        )
    return items


def render_wisps(u, env, items, cfg):
    layer = new_ss_layer()
    d = ImageDraw.Draw(layer)
    guide_alpha = int(float(cfg.get("wisp_guide", 6)) * env)
    for it in items:
        p = smoother((u - it["delay"]) / it["dur"])
        if p <= 0:
            continue
        draw_trail(
            d, it["pts"], p, it["trail"], it["color"], it["width"],
            int(it["alpha"] * env), it["head"], guide_alpha=guide_alpha,
        )
    # 先把 2x 超采样层下采样到输出画布，再做同半径的轻模糊；
    # 模糊像素量降到 1/4，视觉上保留游丝柔边，避免在 2560×1440 层上全分辨率模糊。
    layer = finish_ss_layer(layer)
    blur = float(cfg.get("wisp_blur", 0.75))
    if blur > 0:
        layer = layer.filter(ImageFilter.GaussianBlur(blur))
    return layer


def build_orbit(seed):
    rng = np.random.default_rng(seed)
    cx, cy = W * 0.51, H * 0.48
    colors = [(126, 211, 255), (255, 224, 166), (214, 246, 255)]
    items = []
    for i in range(16):
        theta0 = rng.uniform(0, math.tau)
        span = rng.uniform(0.72, 1.34) * (1 if i % 2 else -1)
        rx0 = W * rng.uniform(0.34, 0.48)
        ry0 = H * rng.uniform(0.16, 0.24)
        rot = -0.17 + rng.uniform(-0.05, 0.05)
        pts, depths = [], []
        for k in range(82):
            q = k / 81
            rad = 1.0 - 0.26 * q
            x, y = ellipse_point(cx, cy, rx0 * rad, ry0 * rad, theta0 + span * q, rot)
            pts.append((x * SS, y * SS))
            depths.append(0.5 + 0.5 * math.sin(theta0 + span * q + 0.7))
        depth = rng.uniform(0.55, 1.0)
        items.append(
            {
                "pts": pts,
                "depths": depths,
                "delay": rng.uniform(0.0, 0.20),
                "dur": rng.uniform(0.70, 0.94),
                "width": 2.0 + 3.5 * depth,
                "alpha": int(132 + 112 * depth),
                "trail": int(32 + 26 * depth),
                "head": 2.5 + 3.0 * depth,
                "color": colors[i % len(colors)],
            }
        )
    return items


def render_orbit(u, env, items):
    layer = new_ss_layer()
    d = ImageDraw.Draw(layer)
    cx, cy = W * 0.51, H * 0.48
    for scale, ring_alpha, width in ((1.0, 30, 1.6), (0.72, 15, 1.0)):
        ring = [
            ellipse_point(cx, cy, W * 0.41 * scale, H * 0.205 * scale, k / 140 * math.tau, -0.17)
            for k in range(141)
        ]
        ring = [(x * SS, y * SS) for x, y in ring]
        d.line(ring, fill=(150, 220, 255, int(ring_alpha * env)), width=int(width * SS))
    for it in items:
        p = smoother((u - it["delay"]) / it["dur"])
        if p <= 0:
            continue
        head = int(p * (len(it["pts"]) - 1))
        depth = it["depths"][head]
        draw_trail(
            d, it["pts"], p, it["trail"], it["color"],
            it["width"] * (0.78 + 0.48 * depth),
            int(it["alpha"] * env * (0.64 + 0.52 * depth)),
            it["head"] * (0.72 + 0.62 * depth),
            guide_alpha=int(34 * env * (0.55 + 0.45 * depth)),
        )
    return finish_ss_layer(layer)


def build_bokeh(seed, cfg):
    rng = np.random.default_rng(seed)
    d = np.array([0.86, 0.51], dtype=np.float32)
    d /= np.linalg.norm(d)
    n = np.array([-d[1], d[0]], dtype=np.float32)
    colors = [(180, 224, 255), (214, 236, 255), (218, 255, 239), (255, 232, 190)]
    count = int(cfg.get("bokeh_count", 14))
    spread = float(cfg.get("bokeh_spread", 170))
    wobble_amp = float(cfg.get("bokeh_wobble", 7))
    rmin = float(cfg.get("bokeh_rmin", 3.6))
    rmax = float(cfg.get("bokeh_rmax", 9.0))
    alpha_scale = float(cfg.get("bokeh_alpha", 0.82))
    layers = max(1, int(cfg.get("bokeh_layers", 1)))
    items = []
    for i in range(count):
        if layers > 1:
            layer_idx = i % layers
            layer_t = layer_idx / max(1, layers - 1)
            depth = clamp01(0.42 + 0.58 * layer_t + rng.uniform(-0.045, 0.045))
            band = (layer_t - 0.5) * spread * 1.35
            offset = band + rng.uniform(-spread * 0.16, spread * 0.16)
        else:
            depth = rng.uniform(0.42, 1.0)
            offset = rng.uniform(-spread, spread)
        phase = rng.uniform(0, math.tau)
        wobble = rng.uniform(wobble_amp * 0.5, wobble_amp * 1.25) * (0.65 + 0.35 * depth)
        q0 = rng.uniform(-0.16, 0.62)
        q1 = min(1.18, q0 + rng.uniform(0.28, 0.58))
        pts = []
        for k in range(82):
            q = q0 + (q1 - q0) * k / 81
            qn = clamp01((q + 0.16) / 1.32)
            wave = math.sin(q * math.tau * 1.08 + phase) * wobble
            bow = 10.0 * math.sin(math.pi * qn) * (0.4 + depth)
            p = np.array([W * 0.5, H * 0.5]) + d * (q * 1600 - 800) + n * (offset + wave + bow)
            pts.append((float(p[0] * SS), float(p[1] * SS)))
        items.append(
            {
                "pts": pts,
                "delay": rng.uniform(0.0, 0.16),
                "dur": rng.uniform(0.80, 1.00),
                "depth": depth,
                "radius": rmin + (rmax - rmin) * depth,
                "alpha": int((105 + 115 * depth) * alpha_scale),
                "color": colors[i % len(colors)],
            }
        )
    return items


def render_bokeh(u, env, items, cfg):
    layer = new_ss_layer()
    d = ImageDraw.Draw(layer)
    ghost_count = int(cfg.get("bokeh_ghosts", 7))
    for it in items:
        p = smoother((u - it["delay"]) / it["dur"])
        if p <= 0:
            continue
        head = int(p * (len(it["pts"]) - 1))
        # 多枚连续圆斑构成柔和运动模糊，不使用锐利线段。
        for ghost in range(ghost_count):
            idx = max(0, head - ghost * 2)
            x, y = it["pts"][idx]
            r = it["radius"] * SS * (1.0 - ghost * 0.105)
            aa = int(it["alpha"] * env * (0.18 if ghost else 0.72) * (1.0 - ghost / (ghost_count + 1.0)))
            d.ellipse(
                (x - r * 2.2, y - r * 2.2, x + r * 2.2, y + r * 2.2),
                fill=(*it["color"], max(0, aa // 4)),
            )
            d.ellipse(
                (x - r, y - r, x + r, y + r),
                fill=(*it["color"], max(0, aa)),
            )
        x, y = it["pts"][head]
        r = it["radius"] * SS * 0.34
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, int(140 * env)))
    blur = float(cfg.get("bokeh_blur", 0.0))
    if blur > 0:
        layer = layer.filter(ImageFilter.GaussianBlur(blur * SS))
    return finish_ss_layer(layer)


def parallax_base(u, cfg):
    pe = math.sin(math.pi * clamp01(u))
    zoom = 1.0 + float(cfg.get("parallax_zoom", 0.012)) * pe
    dx = W * float(cfg.get("parallax_dx", 0.006)) * pe
    dy = H * float(cfg.get("parallax_dy", -0.003)) * pe
    cx, cy = W / 2.0, H / 2.0
    mat = np.array(
        [
            [zoom, 0.0, cx * (1.0 - zoom) + dx],
            [0.0, zoom, cy * (1.0 - zoom) + dy],
        ],
        dtype=np.float32,
    )
    return cv2.warpAffine(
        BASE_RGB.astype(np.uint8),
        mat,
        (W, H),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REFLECT,
    )


# ----------------------------- 调度与渲染 -----------------------------

def build_state(variant):
    cfg = variant.get("cfg", {})
    family = variant["family"]
    state = {"tiles": build_tiles(variant["seed"], variant)}
    if family == "wisp":
        state["particles"] = build_wisps(variant["seed"] + 11, cfg)
    else:
        state["particles"] = build_bokeh(variant["seed"] + 33, cfg)
    return state


def render_frame(variant, state, t):
    u, env, final_mix = timeline(t)
    cfg = variant.get("cfg", {})
    family = variant["family"]

    if family == "bokeh" and float(cfg.get("parallax_zoom", 0.0)) > 0:
        base = Image.fromarray(parallax_base(u, cfg), "RGB")
    else:
        base = BASE_PIL

    base = render_blocks(base, u, env, t, state["tiles"], cfg)
    arr = np.asarray(base, dtype=np.float32) * VIGNETTE
    arr = apply_sweep(arr, u, env, cfg)

    if family == "wisp":
        overlay = render_wisps(u, env, state["particles"], cfg)
    else:
        overlay = render_bokeh(u, env, state["particles"], cfg)
    arr = glow_composite(arr, overlay, float(cfg.get("composite_gain", 1.08)))

    if final_mix > 0:
        arr = arr * (1.0 - final_mix) + BASE_VIGNETTED * final_mix
    if t < 0.55:
        arr = BASE_VIGNETTED
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def make_preview():
    times = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.2]
    tw, th, lh = 320, 180, 24
    sheet = Image.new("RGB", (tw * len(times), (th + lh) * len(VARIANTS)), "white")
    draw = ImageDraw.Draw(sheet)
    for row, variant in enumerate(VARIANTS):
        state = build_state(variant)
        for col, t in enumerate(times):
            frame = render_frame(variant, state, t).resize((tw, th), Image.Resampling.LANCZOS)
            x, y = col * tw, row * (th + lh)
            sheet.paste(frame, (x, y + lh))
            draw.text((x + 6, y + 5), f"{variant['key']} {t:.1f}s", fill=(15, 25, 38))
    out = QA_ROOT / "coordinated-six-preview.jpg"
    sheet.save(out, quality=92)
    return out


def ffprobe_json(path):
    p = run_hidden(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration,size,bit_rate:stream=index,codec_type,codec_name,codec_tag_string,width,height,nb_frames,avg_frame_rate",
            "-of", "json", str(path),
        ],
        capture=True,
    )
    return json.loads(p.stdout)


def motion_metrics(path):
    cap = cv2.VideoCapture(str(path))
    prev = None
    prev2 = None
    diffs = []
    accels = []
    frames = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        gray = gray.astype(np.float32)
        frames += 1
        if prev is not None:
            diff = float(np.mean(np.abs(gray - prev)))
            diffs.append(diff)
            if prev2 is not None:
                accels.append(float(np.mean(np.abs(gray - 2.0 * prev + prev2))))
        prev2, prev = prev, gray
    cap.release()
    if not diffs:
        raise RuntimeError("no frames decoded for motion metrics")
    return {
        "decoded_frames": frames,
        "mean_frame_diff": round(float(np.mean(diffs)), 4),
        "max_frame_diff": round(float(np.max(diffs)), 4),
        "mean_second_difference": round(float(np.mean(accels)), 4),
        "max_second_difference": round(float(np.max(accels)), 4),
        "zero_diff_frames": int(sum(d < 1e-6 for d in diffs)),
    }


def render_video(variant):
    out_dir = VIDEO_ROOT / variant["folder"]
    out_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = out_dir / f"character__{variant['key']}__8s-720p60-hevc.mp4"
    log_path = LOG_ROOT / f"{variant['key']}-ffmpeg.log"
    state = build_state(variant)

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-",
        "-an",
        "-c:v", "hevc_nvenc", "-preset", "p7", "-tune", "hq",
        "-rc", "vbr", "-cq", "19", "-b:v", "6M", "-maxrate", "12M",
        "-bufsize", "18M", "-rc-lookahead", "32", "-spatial-aq", "1",
        "-b_ref_mode", "middle", "-multipass", "fullres",
        "-pix_fmt", "yuv420p", "-tag:v", "hvc1",
        "-color_range", "tv", "-colorspace", "bt709",
        "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart",
        str(out_mp4),
    ]

    with log_path.open("wb") as logf:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=logf,
            stderr=subprocess.STDOUT,
            creationflags=NO_WINDOW_FLAGS,
            startupinfo=hidden_startupinfo(),
        )
        assert proc.stdin is not None
        try:
            for n in range(FRAMES):
                frame = render_frame(variant, state, n / FPS)
                proc.stdin.write(np.ascontiguousarray(frame, dtype=np.uint8).tobytes())
            proc.stdin.close()
            code = proc.wait()
        except Exception:
            proc.kill()
            proc.wait()
            raise
    if code != 0:
        raise RuntimeError(f"ffmpeg failed {variant['key']} code={code} log={log_path}")
    if not out_mp4.exists() or out_mp4.stat().st_size < 100_000:
        raise RuntimeError(f"output missing or too small: {out_mp4}")

    meta = ffprobe_json(out_mp4)
    video = next(s for s in meta["streams"] if s["codec_type"] == "video")
    audio = [s for s in meta["streams"] if s["codec_type"] == "audio"]
    assert video["codec_name"] == "hevc" and video.get("codec_tag_string") == "hvc1"
    assert int(video["nb_frames"]) == FRAMES, video
    assert video["avg_frame_rate"] == "60/1", video
    assert int(video["width"]) == W and int(video["height"]) == H
    assert not audio

    decode = run_hidden(["ffmpeg", "-v", "error", "-i", str(out_mp4), "-f", "null", "-"], capture=True, check=False)
    if decode.returncode != 0:
        raise RuntimeError(decode.stderr)

    contact = QA_ROOT / f"{variant['key']}-contact.jpg"
    run_hidden([
        "ffmpeg", "-y", "-v", "error", "-i", str(out_mp4),
        "-vf", "fps=1,scale=320:180,tile=4x2:margin=6:padding=4",
        "-frames:v", "1", str(contact),
    ])

    consecutive = QA_ROOT / f"{variant['key']}-consecutive-150.jpg"
    run_hidden([
        "ffmpeg", "-y", "-v", "error", "-i", str(out_mp4),
        "-vf", "select='between(n\\,150\\,157)',scale=320:180,tile=4x2:margin=4:padding=4",
        "-fps_mode", "passthrough", "-frames:v", "1", str(consecutive),
    ])

    motion = motion_metrics(out_mp4)
    result = {
        "variant": variant["key"],
        "title": variant["title"],
        "file": str(out_mp4),
        "size_mb": round(out_mp4.stat().st_size / 1024 / 1024, 2),
        "duration_s": DURATION,
        "frames": FRAMES,
        "fps": FPS,
        "width": W,
        "height": H,
        "codec": video["codec_name"],
        "tag": video.get("codec_tag_string"),
        "audio_streams": len(audio),
        "decode_gate": "pass",
        "motion": motion,
        "contact_sheet": str(contact),
        "consecutive_sheet": str(consecutive),
        "ffmpeg_log": str(log_path),
    }
    (QA_ROOT / f"{variant['key']}-gate.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--only", nargs="*", default=[v["key"] for v in VARIANTS])
    args = parser.parse_args()

    if args.preview:
        print(str(make_preview()))
        return

    selected = [v for v in VARIANTS if v["key"] in args.only]
    results = []
    for variant in selected:
        print(f"[render] {variant['key']}", flush=True)
        result = render_video(variant)
        results.append(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)

    out = QA_ROOT / "render-results.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(str(out), flush=True)


if __name__ == "__main__":
    main()
