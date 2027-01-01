# -*- coding: utf-8 -*-
"""生成启动画面位图。

原生 Win32 启动窗口直接显示这张 BMP，避免在 Qt 字体数据库初始化前调用
GDI/Qt 文字接口。位图中的文字是预渲染资产，不参与运行时字体枚举。
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "assets" / "splash.bmp"
ICON = ROOT / "assets" / "app-icon.png"

WIDTH = 960
HEIGHT = 540

FONT_CANDIDATES = {
    "bold": [
        str(ROOT / "assets" / "fonts" / "DouyinSans" / "DouyinSansBold.ttf"),
        r"C:\Windows\Fonts\MiSans Demibold.TTF",
        r"C:\Windows\Fonts\MiSans Bold.TTF",
        r"C:\Windows\Fonts\msyhbd.ttc",
    ],
    "medium": [
        str(ROOT / "assets" / "fonts" / "DouyinSans" / "DouyinSansBold.ttf"),
        r"C:\Windows\Fonts\MiSans Medium.TTF",
        r"C:\Windows\Fonts\HarmonyOS Sans SC Medium.TTF",
        r"C:\Windows\Fonts\msyh.ttc",
    ],
    "regular": [
        r"C:\Windows\Fonts\MiSans Regular.TTF",
        r"C:\Windows\Fonts\HarmonyOS Sans SC Regular.TTF",
        r"C:\Windows\Fonts\msyh.ttc",
    ],
}


def load_font(kind: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_CANDIDATES[kind]:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def centered_text(draw: ImageDraw.ImageDraw, y: int, text: str, font, fill: tuple[int, int, int]) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    x = (WIDTH - width) / 2 - bbox[0]
    draw.text((x, y - bbox[1]), text, font=font, fill=fill)
    return None


def main() -> None:
    top = (251, 253, 255)
    bottom = (237, 244, 255)
    image = Image.new("RGB", (WIDTH, HEIGHT), top)
    pixels = image.load()
    for y in range(HEIGHT):
        ratio = y / max(HEIGHT - 1, 1)
        color = tuple(round(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3))
        for x in range(WIDTH):
            pixels[x, y] = color

    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.ellipse((-150, -140, 330, 340), fill=(165, 180, 252, 64))
    od.ellipse((760, 330, 1110, 680), fill=(199, 210, 254, 92))
    od.ellipse((700, -120, 900, 80), fill=(238, 242, 255, 150))
    image = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")

    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH - 1, HEIGHT - 1), outline=(199, 210, 254), width=2)

    if ICON.is_file():
        icon = Image.open(ICON).convert("RGBA")
        icon.thumbnail((118, 118), Image.Resampling.LANCZOS)
        x = (WIDTH - icon.width) // 2
        y = 54
        image.paste(icon, (x, y), icon)

    title_font = load_font("bold", 62)
    english_font = load_font("medium", 24)
    slogan_font = load_font("medium", 29)
    desc_font = load_font("regular", 21)
    status_font = load_font("regular", 19)

    centered_text(draw, 184, "图片动效", title_font, (30, 27, 75))
    centered_text(draw, 258, "pic-motion", english_font, (99, 102, 241))
    centered_text(draw, 306, "让相册壁纸活跃起来", slogan_font, (67, 56, 202))
    centered_text(draw, 362, "图片动效化与视频壁纸生成工具", desc_font, (102, 112, 133))

    # 静态细进度槽，避免在原生窗口里再引入计时器和字体。
    track_x1, track_x2 = 360, 600
    track_y1, track_y2 = 448, 454
    draw.rounded_rectangle((track_x1, track_y1, track_x2, track_y2), radius=3, fill=(224, 231, 255))
    draw.rounded_rectangle((track_x1, track_y1, track_x1 + 92, track_y2), radius=3, fill=(99, 102, 241))
    centered_text(draw, 472, "正在启动…", status_font, (148, 163, 184))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    image.save(OUTPUT, format="BMP")
    print(f"wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
