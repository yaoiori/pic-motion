import argparse
import json
import math
import subprocess
import time
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

# -----------------------------
# 路径与规格
# -----------------------------
SRC_IMAGE = Path(r"J:\壁纸大全\wallpaper effects\微信图片_20241011190735_clear.png")
OUT = Path(r"J:\壁纸大全\wallpaper effects\animated-mist-five-fusion")
BUILD = Path(r"C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat\mist-five-fusion")
QA = BUILD / "qa"
LOG_DIR = BUILD / "logs"
RESULT = BUILD / "render-result-mist-five-fusion.json"

W, H = 1280, 720
LW, LH = 640, 360  # 柔光/雾/水纹均为低频效果，半分辨率计算后放大
FPS = 30
DURATION = 8.0
FRAMES_COUNT = int(round(FPS * DURATION))

OUT.mkdir(parents=True, exist_ok=True)
QA.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)
NO_WINDOW = 0x08000000 | 0x00000200

# -----------------------------
# 坐标与蒙版
# -----------------------------
yy_g, xx_g = np.mgrid[0:H, 0:W]
UU = (xx_g / W).astype(np.float32)
VV = (yy_g / H).astype(np.float32)

ly_g, lx_g = np.mgrid[0:LH, 0:LW]
LU = (lx_g / LW).astype(np.float32)
LV = (ly_g / LH).astype(np.float32)


def ellipse_mask(u, v, cx, cy, rx, ry, blur):
    d = np.sqrt(((u - cx) / rx) ** 2 + ((v - cy) / ry) ** 2)
    m = np.clip(1.0 - d, 0.0, 1.0)
    im = Image.fromarray((m * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(radius=blur))
    return np.asarray(im, dtype=np.float32) / 255.0


FACE_MASK = ellipse_mask(UU, VV, 0.50, 0.405, 0.145, 0.205, 16)
BODY_MASK = ellipse_mask(UU, VV, 0.50, 0.58, 0.245, 0.39, 26)
SUBJECT_MASK = np.clip(FACE_MASK * 0.92 + BODY_MASK * 0.62, 0.0, 1.0)
OUTSIDE_MASK = 1.0 - SUBJECT_MASK
PARTICLE_KEEP = np.clip(1.0 - FACE_MASK * 0.94 - BODY_MASK * 0.34, 0.10, 1.0)
PARTICLE_KEEP_IMG = Image.fromarray((PARTICLE_KEEP * 255).astype(np.uint8), "L")

WIDE_RIM = ellipse_mask(UU, VV, 0.50, 0.50, 0.31, 0.47, 20)
INNER_RIM = ellipse_mask(UU, VV, 0.50, 0.50, 0.255, 0.405, 18)
RIM_MASK = np.clip(WIDE_RIM - INNER_RIM * 0.82, 0.0, 1.0)
RIM_LEFT_W = np.clip(0.62 + 0.55 * (0.52 - UU), 0.18, 1.0)
RIM_RIGHT_W = np.clip(0.62 + 0.55 * (UU - 0.48), 0.18, 1.0)

_vd = np.sqrt(((UU - 0.5) * W / H) ** 2 + (VV - 0.5) ** 2)
VIGNETTE = (1.0 - np.clip((_vd - 0.56) / 0.46, 0, 1) * 0.24).astype(np.float32)

# 半分辨率光效蒙版
L_OUTSIDE = cv2.resize(OUTSIDE_MASK, (LW, LH), interpolation=cv2.INTER_LINEAR)
L_RIM = cv2.resize(RIM_MASK, (LW, LH), interpolation=cv2.INTER_LINEAR)
L_RIM_LW = cv2.resize(RIM_LEFT_W, (LW, LH), interpolation=cv2.INTER_LINEAR)
L_RIM_RW = cv2.resize(RIM_RIGHT_W, (LW, LH), interpolation=cv2.INTER_LINEAR)


def load_base():
    data = np.fromfile(str(SRC_IMAGE), dtype=np.uint8)
    im = Image.open(BytesIO(data)).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.uint8), im


BASE_BGR_RGB, BASE_IMG = load_base()

# -----------------------------
# 数学
# -----------------------------
def clamp01(x):
    return max(0.0, min(1.0, float(x)))


def smoothstep(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def phase(t):
    return 2.0 * math.pi * (t % DURATION) / DURATION


def story(t):
    # 首尾值和导数都为 0，避免 8 秒循环点出现动作方向反折。
    x = clamp01(t / DURATION)
    return 0.5 - 0.5 * math.cos(2.0 * math.pi * x)


def halo(u, v, cx, cy, rx, ry):
    d = np.sqrt(((u - cx) / rx) ** 2 + ((v - cy) / ry) ** 2)
    return np.clip(1.0 - d, 0.0, 1.0).astype(np.float32)


# -----------------------------
# 镜头 + 微风流体：一次 remap
# -----------------------------
def camera_fluid_remap(t, fluid_strength):
    ph = phase(t)
    st = story(t)
    z = 1.034 + 0.0035 * math.sin(2 * ph)
    dx = 2.7 * math.sin(ph)
    dy = 1.13 * math.cos(ph)

    map_x = (W / 2.0 + (xx_g - W / 2.0 - dx) / z).astype(np.float32)
    map_y = (H / 2.0 + (yy_g - H / 2.0 - dy) / z).astype(np.float32)

    amp = fluid_strength * (0.72 + 0.28 * st)
    wx = OUTSIDE_MASK * amp * (
        0.72 * np.sin(7.5 * VV + ph) + 0.34 * np.sin(11.0 * UU - ph)
    )
    wy = OUTSIDE_MASK * amp * 0.52 * (
        np.cos(8.0 * UU + ph) + 0.35 * np.sin(9.0 * VV - ph)
    )
    map_x += wx.astype(np.float32)
    map_y += wy.astype(np.float32)
    return cv2.remap(BASE_BGR_RGB, map_x, map_y, cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REFLECT)


def make_grade(cfg):
    face_keep = FACE_MASK * 0.52 + BODY_MASK * 0.18
    gain = np.asarray(cfg["gain"], dtype=np.float32)
    offset = np.asarray(cfg["offset"], dtype=np.float32)
    mul = (face_keep[..., None] + (1.0 - face_keep[..., None]) * gain).astype(np.float32)
    add = ((1.0 - face_keep[..., None]) * offset).astype(np.float32)
    return mul, add


# -----------------------------
# 半分辨率柔光层
# -----------------------------
def add_fog(light, t, cfg, st):
    ph = phase(t)
    e = 0.70 + 0.30 * st
    color = np.asarray(cfg["fog_color"], dtype=np.float32)
    cx1 = 0.30 + 0.075 * math.sin(ph + cfg["seed"] * 0.01)
    cy1 = 0.38 + 0.050 * math.cos(ph + 0.7)
    cx2 = 0.72 + 0.060 * math.cos(ph + 1.4)
    cy2 = 0.62 + 0.055 * math.sin(ph + 2.1)
    h1 = halo(LU, LV, cx1, cy1, 0.58, 0.68)
    h2 = halo(LU, LV, cx2, cy2, 0.50, 0.62)
    veil = 0.055 + 0.035 * (0.5 + 0.5 * math.sin(ph))
    amount = cfg["fog_alpha"] * e * (0.72 * h1 + 0.52 * h2 + veil)
    light += color * amount[..., None]


def add_rays(light, t, cfg, st):
    if not cfg.get("rays"):
        return
    ph = phase(t)
    lx, ly = cfg["ray_center"]
    ang = np.arctan2((LV - ly) * LH, (LU - lx) * LW)
    rays = np.power(0.5 + 0.5 * np.cos(ang * cfg["ray_count"] + ph), 5.0)
    dist = np.sqrt(((LU - lx) / 0.82) ** 2 + ((LV - ly) / 0.82) ** 2)
    fall = np.clip(1.0 - dist, 0, 1)
    mask = rays * fall * L_OUTSIDE * (0.22 + 0.78 * st) * cfg["ray_alpha"]
    light += np.asarray(cfg["ray_color"], dtype=np.float32) * mask[..., None]


def add_caustics(light, t, cfg, st):
    if not cfg.get("caustics"):
        return
    ph = phase(t)
    c1 = np.sin(16.0 * LU + 2.4 * np.sin(9.0 * LV + ph) + ph)
    c2 = np.sin(15.0 * LV - 2.0 * ph + 2.0 * np.sin(8.0 * LU - ph))
    pattern = np.power(0.5 + 0.5 * c1 * c2, 3.0)
    mask = pattern * L_OUTSIDE * (0.060 + 0.180 * st) * cfg["caustics"]
    light += np.asarray(cfg["caustic_color"], dtype=np.float32) * mask[..., None]


def add_ripples(light, t, cfg, st):
    if not cfg.get("ripples"):
        return
    p0 = (t % DURATION) / DURATION
    r = np.sqrt(((LU - 0.52) * LW / LH) ** 2 + (LV - 0.50) ** 2)
    total = np.zeros_like(LU)
    for k in range(3):
        p = (p0 + k / 3.0) % 1.0
        radius = 0.10 + 0.78 * p
        total += np.exp(-((r - radius) / 0.028) ** 2) * math.sin(math.pi * p)
    mask = total * L_OUTSIDE * (0.220 * st) * cfg["ripples"]
    light += np.asarray(cfg["ripple_color"], dtype=np.float32) * mask[..., None]


def add_sweep(light, t, cfg, st):
    tau = clamp01(t / (DURATION * 0.82))
    center = -0.38 + 1.76 * tau
    coord = LU - 0.40 * LV
    d = np.abs(coord - center)
    core = np.exp(-((d / 0.075) ** 2))
    halo = np.exp(-((d / 0.25) ** 2))
    strength = cfg["sweep_alpha"] * st
    color = core[..., None] * np.array([48, 58, 78], np.float32) + halo[..., None] * np.array([16, 20, 30], np.float32)
    light += color * strength


def make_rim_color(cfg):
    left = np.asarray(cfg["rim_left"], dtype=np.float32)
    right = np.asarray(cfg["rim_right"], dtype=np.float32)
    denom = np.clip(L_RIM_LW[..., None] + L_RIM_RW[..., None], 0.001, None)
    return (left * L_RIM_LW[..., None] + right * L_RIM_RW[..., None]) / denom


def add_rim(light, t, cfg, st, rim_color):
    ph = phase(t)
    pulse = 0.72 + 0.28 * math.sin(ph)
    alpha = L_RIM * (0.42 + 0.92 * st) * pulse
    light += rim_color * alpha[..., None]


# -----------------------------
# 粒子
# -----------------------------
def make_particle_state(seed):
    rng = np.random.default_rng(seed)
    petals, bokeh, motes = [], [], []
    for _ in range(34):
        petals.append({
            "x": rng.uniform(0.06, 0.94), "phase": rng.random(),
            "speed": int(rng.choice([1, 1, 1, 2])), "size": rng.uniform(3.8, 7.8),
            "drift": rng.uniform(0.012, 0.040),
        })
    for _ in range(52):
        bokeh.append({
            "phase": rng.uniform(0, 2 * math.pi), "rx": rng.uniform(0.20, 0.47),
            "ry": rng.uniform(0.17, 0.36), "r": rng.uniform(2.8, 11.5),
            "speed": int(rng.choice([-2, -1, 1, 1, 2])),
            "harmonic": int(rng.integers(1, 4)), "color": int(rng.integers(0, 4)),
        })
    for _ in range(46):
        motes.append({
            "x": rng.uniform(0.08, 0.92), "phase": rng.random(),
            "speed": int(rng.choice([1, 1, 1, 2])), "r": rng.uniform(1.8, 4.4),
            "harmonic": int(rng.integers(1, 3)), "color": int(rng.integers(0, 4)),
        })
    return {"petals": petals, "bokeh": bokeh, "motes": motes}


def mask_layer(layer):
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), PARTICLE_KEEP_IMG))
    return layer


def draw_ribbons(draw, t, cfg, st):
    count = cfg.get("ribbons", 0)
    if count <= 0:
        return
    ph = phase(t)
    colors = cfg["ribbon_colors"]
    for j in range(count):
        pts = []
        base_y = H * (0.16 + 0.17 * j)
        color = colors[j % len(colors)]
        width = int(cfg.get("ribbon_width", 8) + j % 2 * 3)
        alpha = int(cfg.get("ribbon_alpha", 48) * (0.45 + 0.55 * st))
        for k in range(41):
            x = W * k / 40
            y = (base_y
                 + H * 0.045 * math.sin(k * 0.31 + ph + j * 1.7)
                 + H * 0.022 * math.sin(k * 0.67 - 2.0 * ph + j))
            pts.append((x, y))
        draw.line(pts, fill=(*color, max(2, alpha // 5)), width=width * 3, joint="curve")
        draw.line(pts, fill=(*color, alpha), width=width, joint="curve")
        draw.line(pts, fill=(255, 255, 255, max(1, alpha // 4)), width=max(1, width // 3), joint="curve")


def draw_light_wings(draw, t, cfg, st):
    if not cfg.get("wings"):
        return
    ph = phase(t)
    colors = cfg["ribbon_colors"]
    for side in (-1, 1):
        for j in range(10):
            q = j / 9.0
            wave = math.sin(ph * 0.85 + j * 0.55)
            root = (W * (0.50 + side * 0.050), H * (0.61 - 0.060 * q))
            ctrl = (W * (0.50 + side * (0.22 + 0.080 * q)),
                    H * (0.46 - 0.28 * q + 0.012 * wave))
            end = (W * (0.50 + side * (0.31 + 0.035 * math.sin(q * math.pi))),
                   H * (0.13 + 0.43 * q))
            pts = []
            for k in range(33):
                u = k / 32.0
                x = (1-u)**2*root[0] + 2*(1-u)*u*ctrl[0] + u*u*end[0]
                y = (1-u)**2*root[1] + 2*(1-u)*u*ctrl[1] + u*u*end[1]
                pts.append((x, y))
            col = colors[j % len(colors)]
            shimmer = 0.72 + 0.28 * math.sin(ph * 1.25 + j * 0.72)
            a = int((72 + 132 * st) * shimmer)
            draw.line(pts, fill=(*col, max(3, a // 4)), width=18, joint="curve")
            draw.line(pts, fill=(*col, a), width=4, joint="curve")
            draw.line(pts, fill=(245, 252, 255, max(2, a // 3)), width=1, joint="curve")


def draw_particles(img, t, cfg, state, st):
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    detail = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd, dd = ImageDraw.Draw(glow), ImageDraw.Draw(detail)
    ph = phase(t)
    colors = cfg["particle_colors"]

    draw_ribbons(gd, t, cfg, st)
    draw_light_wings(gd, t, cfg, st)

    for p in state["bokeh"]:
        ang = p["phase"] + ph * p["speed"]
        x = W * 0.50 + math.cos(ang) * W * p["rx"]
        y = H * 0.51 + math.sin(ang) * H * p["ry"]
        tw = 0.55 + 0.45 * math.sin(p["harmonic"] * ph + p["phase"])
        a = int((10 + 48 * st) * tw * cfg.get("bokeh_alpha", 1.0))
        r = p["r"] * (0.85 + 0.25 * st)
        col = colors[p["color"]]
        gd.ellipse((x - r * 1.9, y - r * 1.9, x + r * 1.9, y + r * 1.9), fill=(*col, max(2, a // 4)))
        gd.ellipse((x - r, y - r, x + r, y + r), fill=(*col, a))

    for p in state["motes"]:
        q = (p["phase"] + p["speed"] * t / DURATION) % 1.0
        x = W * (p["x"] + 0.018 * math.sin(2 * math.pi * q + p["phase"] * 6.28))
        y = H * (1.03 - 1.08 * q)
        tw = 0.55 + 0.45 * math.sin(p["harmonic"] * ph + p["phase"] * 6.28)
        a = int((34 + 112 * st) * tw * math.sin(math.pi * q) * cfg.get("mote_alpha", 1.0))
        if a <= 2:
            continue
        r = p["r"]
        col = colors[p["color"]]
        dd.ellipse((x - r * 2.2, y - r * 2.2, x + r * 2.2, y + r * 2.2), fill=(*col, a // 4))
        dd.ellipse((x - r, y - r, x + r, y + r), fill=(*col, a))

    pc = cfg["petal_color"]
    for p in state["petals"]:
        q = (p["phase"] + p["speed"] * t / DURATION) % 1.0
        x = W * (p["x"] + p["drift"] * math.sin(2 * math.pi * q + p["phase"] * 6.28))
        y = H * (1.04 - 1.10 * q)
        a = int((30 + 104 * st) * math.sin(math.pi * q) * cfg.get("petal_alpha", 1.0))
        if a <= 2:
            continue
        s = p["size"]
        dd.ellipse((x - s, y - s * 0.58, x + s, y + s * 0.58), fill=(*pc, a))

    glow = mask_layer(glow).filter(ImageFilter.GaussianBlur(radius=3.0))
    detail = mask_layer(detail).filter(ImageFilter.GaussianBlur(radius=0.65))
    out = Image.alpha_composite(img.convert("RGBA"), glow)
    out = Image.alpha_composite(out, detail)
    return out.convert("RGB")


# -----------------------------
# 版本
# -----------------------------
VARIANTS = [
    {
        "tag": "01-moon-flower-snow", "seed": 8101,
        "gain": (0.88, 0.95, 1.08), "offset": (2, 5, 12),
        "fog_color": (116, 158, 214), "fog_alpha": 0.24,
        "rim_left": (92, 178, 255), "rim_right": (214, 232, 255),
        "rays": True, "ray_center": (0.82, 0.12), "ray_count": 10,
        "ray_color": (178, 214, 255), "ray_alpha": 0.20,
        "ribbons": 1, "ribbon_colors": [(190, 224, 255)], "ribbon_alpha": 38,
        "petal_color": (238, 246, 255),
        "particle_colors": [(210, 232, 255), (255, 232, 246), (255, 246, 218), (190, 246, 255)],
        "fluid": 0.75, "sweep_alpha": 0.52, "petal_alpha": 0.95, "bokeh_alpha": 1.0, "mote_alpha": 0.72,
    },
    {
        "tag": "02-galaxy-firefly-river", "seed": 8202,
        "gain": (0.82, 0.90, 1.10), "offset": (3, 4, 14),
        "fog_color": (92, 104, 210), "fog_alpha": 0.27,
        "rim_left": (80, 220, 255), "rim_right": (178, 122, 255),
        "ripples": True, "ripple_color": (126, 190, 255), "ripples": 0.72,
        "ribbons": 3, "ribbon_colors": [(80, 220, 255), (168, 122, 255), (112, 255, 218)],
        "rays": True, "ray_center": (0.16, 0.14), "ray_count": 9,
        "ray_color": (132, 190, 255), "ray_alpha": 0.15, "ray_speed": 0.32,
        "ribbon_alpha": 76, "ribbon_width": 9,
        "petal_color": (190, 220, 255), "petal_alpha": 0.42,
        "particle_colors": [(112, 240, 255), (190, 142, 255), (255, 236, 168), (132, 255, 214)],
        "fluid": 1.15, "sweep_alpha": 0.46, "bokeh_alpha": 1.18, "mote_alpha": 1.25,
    },
    {
        "tag": "03-warm-dawn-golden-petals", "seed": 8303,
        "gain": (1.06, 1.00, 0.91), "offset": (10, 5, 0),
        "fog_color": (232, 178, 118), "fog_alpha": 0.22,
        "rim_left": (255, 214, 150), "rim_right": (255, 236, 205),
        "rays": True, "ray_center": (0.16, 0.10), "ray_count": 12,
        "ray_color": (255, 214, 150), "ray_alpha": 0.24, "ray_speed": 0.28,
        "ribbons": 2, "ribbon_colors": [(255, 214, 158), (255, 188, 205)], "ribbon_alpha": 48,
        "petal_color": (255, 232, 214), "petal_alpha": 1.12,
        "particle_colors": [(255, 220, 150), (255, 238, 204), (255, 198, 214), (255, 248, 226)],
        "fluid": 0.82, "sweep_alpha": 0.48, "bokeh_alpha": 1.08, "mote_alpha": 1.05,
    },
    {
        "tag": "04-glass-water-mirror-moon", "seed": 8404,
        "gain": (0.86, 0.98, 1.05), "offset": (2, 7, 10),
        "fog_color": (112, 196, 214), "fog_alpha": 0.23,
        "rim_left": (120, 236, 255), "rim_right": (198, 246, 255),
        "caustics": True, "caustic_color": (126, 232, 255), "caustics": 1.0,
        "ripples": True, "ripple_color": (170, 246, 255), "ripples": 0.82,
        "ribbons": 2, "ribbon_colors": [(150, 238, 255), (210, 250, 255)], "ribbon_alpha": 42,
        "petal_color": (220, 250, 255), "petal_alpha": 0.62,
        "particle_colors": [(170, 244, 255), (214, 255, 250), (190, 226, 255), (240, 255, 255)],
        "fluid": 1.35, "sweep_alpha": 0.62, "bokeh_alpha": 0.92, "mote_alpha": 0.72,
    },
    {
        "tag": "05-neon-night-light-wings", "seed": 8505,
        "gain": (0.82, 0.90, 1.12), "offset": (3, 3, 15),
        "fog_color": (104, 92, 210), "fog_alpha": 0.25,
        "rim_left": (48, 230, 255), "rim_right": (255, 88, 214),
        "rays": True, "ray_center": (0.50, 0.08), "ray_count": 14,
        "ray_color": (150, 120, 255), "ray_alpha": 0.16, "ray_speed": 0.42,
        "ribbons": 3, "ribbon_colors": [(48, 230, 255), (255, 88, 214), (132, 120, 255), (92, 255, 226)],
        "ribbon_alpha": 72, "ribbon_width": 8,
        "petal_color": (214, 232, 255), "petal_alpha": 0.36,
        "particle_colors": [(72, 238, 255), (255, 104, 220), (154, 128, 255), (120, 255, 226)],
        "fluid": 1.05, "sweep_alpha": 0.58, "bokeh_alpha": 1.12, "mote_alpha": 1.35,
    },
]

GRADE = {v["tag"]: make_grade(v) for v in VARIANTS}
RIM_COLOR = {v["tag"]: make_rim_color(v) for v in VARIANTS}
PARTICLE_STATE = {v["tag"]: make_particle_state(v["seed"]) for v in VARIANTS}


def render_frame(cfg, t):
    st = story(t)
    frame = camera_fluid_remap(t, cfg["fluid"]).astype(np.float32)
    mul, add = GRADE[cfg["tag"]]
    frame = frame * mul + add

    light = np.zeros((LH, LW, 3), dtype=np.float32)
    add_fog(light, t, cfg, st)
    add_rays(light, t, cfg, st)
    add_caustics(light, t, cfg, st)
    add_ripples(light, t, cfg, st)
    add_sweep(light, t, cfg, st)
    add_rim(light, t, cfg, st, RIM_COLOR[cfg["tag"]])

    light_full = cv2.resize(light, (W, H), interpolation=cv2.INTER_LINEAR)
    frame = np.clip(frame + light_full, 0, 255) * VIGNETTE[..., None]
    img = Image.fromarray(np.clip(frame, 0, 255).astype(np.uint8), "RGB")
    return draw_particles(img, t, cfg, PARTICLE_STATE[cfg["tag"]], st)


def run_no_window(cmd):
    return subprocess.run(cmd, check=True, creationflags=NO_WINDOW)


def probe(path):
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration,size,bit_rate:stream=index,codec_type,codec_name,codec_tag_string,width,height,nb_frames,avg_frame_rate,channels,sample_rate,bit_rate",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True, encoding="utf-8", creationflags=NO_WINDOW,
    )
    return json.loads(res.stdout)


def contact_sheet(mp4, qa_dir, tag):
    indices = [8, 72, 120, 168, 232]
    thumbs = []
    for idx in indices:
        fp = qa_dir / f"frame-{idx:03d}.jpg"
        run_no_window(["ffmpeg", "-y", "-v", "error", "-i", str(mp4),
                       "-vf", f"select=eq(n\\,{idx})", "-frames:v", "1", "-q:v", "2", str(fp)])
        thumbs.append(Image.open(fp).resize((224, 126), Image.Resampling.LANCZOS))
    sheet = Image.new("RGB", (224 * 5, 150), (245, 247, 250))
    d = ImageDraw.Draw(sheet)
    for i, thumb in enumerate(thumbs):
        sheet.paste(thumb, (i * 224, 24))
        d.text((i * 224 + 7, 7), f"{tag[:28]} {i+1}", fill=(20, 28, 40))
    path = qa_dir / "contact.jpg"
    sheet.save(path, quality=92)
    return path


def render_video(cfg):
    tag = cfg["tag"]
    mp4 = OUT / f"character__mist-{tag}__8s-720p-hq-hevc.mp4"
    log_path = LOG_DIR / f"{tag}.ffmpeg.log"
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-an",
        "-c:v", "hevc_nvenc", "-preset", "p7", "-tune", "hq",
        "-rc", "vbr", "-cq", "20", "-b:v", "2500k", "-maxrate", "4000k", "-bufsize", "5000k",
        "-qmin", "18", "-qmax", "28", "-rc-lookahead", "32", "-spatial-aq", "1",
        "-pix_fmt", "yuv420p", "-b_ref_mode", "middle", "-multipass", "fullres",
        "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-tag:v", "hvc1", str(mp4),
    ]
    started = time.time()
    with log_path.open("wb") as logf:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=logf, creationflags=NO_WINDOW)
        try:
            for n in range(FRAMES_COUNT):
                proc.stdin.write(render_frame(cfg, n / FPS).tobytes())
            proc.stdin.close()
            code = proc.wait()
        except Exception:
            proc.kill()
            raise
        if code != 0:
            tail = log_path.read_text(encoding="utf-8", errors="ignore")[-3000:]
            raise RuntimeError(f"ffmpeg failed {tag} code={code}\n{tail}")

    if not mp4.exists() or mp4.stat().st_size < 100_000:
        raise RuntimeError(f"bad output {mp4}")

    meta = probe(mp4)
    video = next(s for s in meta["streams"] if s.get("codec_type") == "video")
    audio = [s for s in meta["streams"] if s.get("codec_type") == "audio"]
    if audio:
        raise RuntimeError(f"{tag}: audio stream must not exist")
    if video.get("codec_name") != "hevc" or video.get("codec_tag_string") != "hvc1":
        raise RuntimeError(f"{tag}: not HEVC/hvc1")
    if int(video["nb_frames"]) != FRAMES_COUNT:
        raise RuntimeError(f"{tag}: wrong frame count")
    if (int(video["width"]), int(video["height"])) != (W, H):
        raise RuntimeError(f"{tag}: wrong size")

    decode = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-f", "null", "-"],
                            capture_output=True, text=True, creationflags=NO_WINDOW)
    if decode.returncode != 0:
        raise RuntimeError(f"{tag}: decode failed {decode.stderr[-2000:]}")

    qa_dir = QA / tag
    qa_dir.mkdir(parents=True, exist_ok=True)
    contact = contact_sheet(mp4, qa_dir, tag)
    result = {
        "tag": tag, "file": mp4.name, "path": str(mp4),
        "duration_s": DURATION, "frames": FRAMES_COUNT, "resolution": f"{W}x{H}",
        "codec": "hevc", "tag_string": "hvc1", "audio_streams": 0,
        "video_kbps": round(int(video.get("bit_rate", 0)) / 1000, 1),
        "format_kbps": round(int(meta["format"].get("bit_rate", 0)) / 1000, 1),
        "size_mb": round(mp4.stat().st_size / 1024 / 1024, 2),
        "elapsed_s": round(time.time() - started, 1), "contact": str(contact),
    }
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return result


def bench(frames=24):
    for cfg in VARIANTS:
        t0 = time.time()
        for n in range(frames):
            render_frame(cfg, n / FPS)
        ms = (time.time() - t0) / frames * 1000
        print(f"{cfg['tag']}: {ms:.1f} ms/frame, est {ms * FRAMES_COUNT / 1000:.1f}s/video", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bench", action="store_true")
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    if args.bench:
        bench()
        return
    selected = VARIANTS
    if args.only.strip():
        keys = [x.strip() for x in args.only.split(",") if x.strip()]
        selected = [v for v in VARIANTS if any(k in v["tag"] for k in keys)]
    results = []
    for cfg in selected:
        print(f"== render {cfg['tag']} ==", flush=True)
        results.append(render_video(cfg))
    RESULT.write_text(json.dumps({"source": str(SRC_IMAGE), "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"DONE {len(results)} -> {OUT}", flush=True)


if __name__ == "__main__":
    main()
