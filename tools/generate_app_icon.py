# -*- coding: utf-8 -*-
"""Generate the Pic-Motion application icon.

The icon is drawn from primitives so the project does not depend on a binary
design source.  The final ICO contains the standard Windows taskbar sizes;
the 512px PNG is also used by the native splash generator.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
PNG_OUTPUT = ASSETS / "app-icon.png"
ICO_OUTPUT = ASSETS / "app-icon.ico"

SIZE = 1024
TILE_RADIUS = 224


def _color(value: str) -> tuple[int, int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4)) + (255,)


def _vertical_gradient(
    size: int, top: str, bottom: str, width: int | None = None, height: int | None = None
) -> Image.Image:
    width = width or size
    height = height or size
    top_rgb = _color(top)
    bottom_rgb = _color(bottom)
    strip = Image.new("RGBA", (1, height))
    pixels = strip.load()
    for y in range(height):
        ratio = y / max(height - 1, 1)
        pixels[0, y] = tuple(
            round(top_rgb[i] + (bottom_rgb[i] - top_rgb[i]) * ratio)
            for i in range(4)
        )
    return strip.resize((width, height), Image.Resampling.BILINEAR)


def _rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size - 1, size - 1), radius=radius, fill=255
    )
    return mask


def _gradient_circle(diameter: int, top: str, bottom: str) -> Image.Image:
    gradient = _vertical_gradient(diameter, top, bottom)
    mask = Image.new("L", (diameter, diameter), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, diameter - 1, diameter - 1), fill=255)
    gradient.putalpha(mask)
    return gradient


def _draw_sparkle(draw: ImageDraw.ImageDraw, cx: int, cy: int, radius: int, fill) -> None:
    points = [
        (cx, cy - radius),
        (cx + radius * 0.24, cy - radius * 0.24),
        (cx + radius, cy),
        (cx + radius * 0.24, cy + radius * 0.24),
        (cx, cy + radius),
        (cx - radius * 0.24, cy + radius * 0.24),
        (cx - radius, cy),
        (cx - radius * 0.24, cy - radius * 0.24),
    ]
    draw.polygon(points, fill=fill)


def _draw_round_line(
    draw: ImageDraw.ImageDraw,
    start: tuple[int, int],
    end: tuple[int, int],
    width: int,
    fill,
) -> None:
    draw.line((start, end), fill=fill, width=width)
    radius = width / 2
    for x, y in (start, end):
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)


def build_icon() -> Image.Image:
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    # Brand tile: bright blue into cyan, matching the in-app title gradient.
    tile = _vertical_gradient(SIZE, "#2563eb", "#06b6d4")
    glow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse((548, -230, 1210, 432), fill=(191, 219, 254, 58))
    glow_draw.ellipse((-240, 640, 350, 1230), fill=(30, 58, 138, 92))
    glow = glow.filter(ImageFilter.GaussianBlur(72))
    tile = Image.alpha_composite(tile, glow)
    tile.putalpha(_rounded_mask(SIZE, TILE_RADIUS))
    canvas = Image.alpha_composite(canvas, tile)

    # Soft shadow under the picture card.
    shadow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.rounded_rectangle(
        (214, 258, 724, 642), radius=82, fill=(15, 23, 42, 76)
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(30))
    canvas = Image.alpha_composite(canvas, shadow)

    # White picture card with a clipped landscape.
    card_outer = (204, 226, 724, 632)
    card_inner = (214, 236, 714, 622)
    card_mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(card_mask).rounded_rectangle(card_outer, radius=82, fill=255)
    card = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    card_draw = ImageDraw.Draw(card)
    card_draw.rounded_rectangle(card_outer, radius=82, fill=(255, 255, 255, 255))

    landscape = _vertical_gradient(
        386, "#eff6ff", "#a5f3fc",
        width=card_inner[2] - card_inner[0],
        height=card_inner[3] - card_inner[1],
    )
    card.paste(landscape, (card_inner[0], card_inner[1]))
    landscape_draw = ImageDraw.Draw(card)
    landscape_draw.ellipse((520, 306, 628, 414), fill=(254, 249, 195, 245))
    landscape_draw.polygon(
        [(214, 526), (348, 392), (454, 486), (548, 404), (714, 536), (714, 622), (214, 622)],
        fill=(96, 165, 250, 255),
    )
    landscape_draw.polygon(
        [(214, 578), (350, 456), (470, 562), (586, 470), (714, 586), (714, 622), (214, 622)],
        fill=(37, 99, 235, 255),
    )
    landscape_draw.polygon(
        [(348, 392), (382, 426), (358, 418), (336, 438), (318, 420)],
        fill=(219, 234, 254, 235),
    )
    card.putalpha(card_mask)
    canvas = Image.alpha_composite(canvas, card)

    # Motion badge: a compact play button overlapping the picture.
    badge_shadow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    badge_shadow_draw = ImageDraw.Draw(badge_shadow)
    badge_shadow_draw.ellipse((566, 506, 782, 722), fill=(15, 23, 42, 70))
    badge_shadow = badge_shadow.filter(ImageFilter.GaussianBlur(18))
    canvas = Image.alpha_composite(canvas, badge_shadow)

    badge_draw = ImageDraw.Draw(canvas)
    badge_draw.ellipse((558, 486, 774, 702), fill=(255, 255, 255, 255))
    badge_gradient = _gradient_circle(184, "#1d4ed8", "#06b6d4")
    canvas.alpha_composite(badge_gradient, (574, 502))
    badge_draw = ImageDraw.Draw(canvas)
    badge_draw.polygon(
        [(652, 548), (652, 640), (736, 594)],
        fill=(255, 255, 255, 255),
    )

    # Three diagonal speed lines make the still-image-to-motion idea explicit.
    motion = ImageDraw.Draw(canvas)
    _draw_round_line(motion, (166, 790), (410, 724), 26, (255, 255, 255, 236))
    _draw_round_line(motion, (206, 842), (390, 792), 22, (186, 230, 253, 226))
    _draw_round_line(motion, (250, 884), (356, 856), 18, (255, 255, 255, 205))

    # One effect sparkle for a recognizable app-icon silhouette.
    _draw_sparkle(motion, 806, 202, 48, (255, 255, 255, 235))

    return canvas


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    icon = build_icon()
    icon.resize((512, 512), Image.Resampling.LANCZOS).save(PNG_OUTPUT, format="PNG")
    icon.save(
        ICO_OUTPUT,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"wrote {PNG_OUTPUT} ({PNG_OUTPUT.stat().st_size} bytes)")
    print(f"wrote {ICO_OUTPUT} ({ICO_OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
