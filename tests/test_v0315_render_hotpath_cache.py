# -*- coding: utf-8 -*-
"""v0.3.15 历史渲染脚本热点缓存的像素等价测试。"""
from __future__ import annotations

import importlib.util
import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from wallpaper_studio import legacy_worker

ROOT = Path(__file__).resolve().parents[1]


def load_legacy_module(filename: str, work: Path):
    scripts_dir = work / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    dst = scripts_dir / filename
    shutil.copy2(ROOT / "legacy_scripts" / filename, dst)

    values = {
        "input_dir": work / "input",
        "prepared": work / "input" / "prepared.png",
        "raw_out": work / "raw_out",
        "build_dir": work / "build",
        "frames_dir": work / "frames",
        "qa_dir": work / "qa",
        "logs_dir": work / "logs",
        "scripts_dir": scripts_dir,
        "result_json": work / "build" / "result.json",
    }
    for key, path in values.items():
        if key not in {"prepared", "result_json"}:
            path.mkdir(parents=True, exist_ok=True)

    legacy_worker.rewrite_script_paths(
        dst, values, target_w=96, target_h=54,
        render_size="target", native_size=None,
    )
    module_name = f"legacy_under_test_{filename.removesuffix('.py')}"
    spec = importlib.util.spec_from_file_location(module_name, dst)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def original_radial_shatter(base, p, size):
    """v0.3.15 优化前的全屏临时层实现，作为等价基线。"""
    w, h = size
    q = 0.5 - 0.5 * math.cos(2 * math.pi * p)
    canvas = Image.new("RGBA", size, (8, 12, 24, 255))
    cols, rows = 14, 8
    cx, cy = w / 2, h / 2
    for yy in range(rows):
        for xx in range(cols):
            x0, x1 = int(xx * w / cols), int((xx + 1) * w / cols)
            y0, y1 = int(yy * h / rows), int((yy + 1) * h / rows)
            tx, ty = (x0 + x1) / 2, (y0 + y1) / 2
            ang = math.atan2(ty - cy, tx - cx)
            dist = (1 - q) * min(w, h) * (0.18 + 0.08 * ((xx + yy) % 4))
            sx, sy = tx + math.cos(ang) * dist, ty + math.sin(ang) * dist
            block = base[y0:y1, x0:x1]
            layer = Image.fromarray(np.clip(block, 0, 255).astype(np.uint8), "RGB")
            layer = layer.resize((max(1, x1 - x0), max(1, y1 - y0)), Image.Resampling.LANCZOS)
            alpha = int(45 + 180 * q)
            layer_rgba = layer.convert("RGBA")
            alpha_mask = Image.new("L", layer_rgba.size, alpha)
            layer_rgba.putalpha(alpha_mask)
            tmp = Image.new("RGBA", size, (0, 0, 0, 0))
            tmp.paste(layer_rgba, (int(sx - (x1 - x0) / 2), int(sy - (y1 - y0) / 2)), layer_rgba)
            canvas = Image.alpha_composite(canvas, tmp)
    return np.asarray(canvas.convert("RGB")).astype(np.float32)


class RenderHotpathCacheTests(unittest.TestCase):
    def test_radial_dirty_rect_cache_matches_original(self):
        rng = np.random.default_rng(21)
        base = rng.normal(90, 25, size=(54, 96, 3)).astype(np.float32)

        with tempfile.TemporaryDirectory() as temp:
            module = load_legacy_module("render_six_wallpapers.py", Path(temp))
            for p in (0.0, 0.17, 0.5, 0.83, 1.0):
                expected = original_radial_shatter(base, p, (96, 54))
                actual = module.radial_shatter(base, p, (96, 54))
                np.testing.assert_array_equal(actual, expected)

            # 同一源图重复取切块时应命中缓存，而不是每帧重新转换/缩放。
            tiles_first = module.radial_tiles(base, 96, 54)
            tiles_second = module.radial_tiles(base, 96, 54)
            self.assertIs(tiles_first, tiles_second)
            self.assertEqual(len(tiles_first), 14 * 8)

    def test_vignette_factor_matches_original_formula(self):
        with tempfile.TemporaryDirectory() as temp:
            module = load_legacy_module("render_six_wallpapers.py", Path(temp))
            arr = np.full((54, 96, 3), 120, dtype=np.float32)
            actual = module.vignette(arr.copy(), 96, 54)

            yy, xx = np.mgrid[0:54, 0:96]
            u, v = xx / 96, yy / 54
            r = np.sqrt(((u - 0.5) * 96 / 54) ** 2 + (v - 0.5) ** 2)
            dark = np.clip((r - 0.55) / 0.45, 0, 1)
            expected = arr.copy()
            expected[..., 0] *= 1 - dark * 0.25
            expected[..., 1] *= 1 - dark * 0.25
            expected[..., 2] *= 1 - dark * 0.20
            # 缓存系数使用 float32，和原 float64 临时表达式最多差 1 个 float32 ULP；
            # 最终转 uint8 成片时无可见差异。
            np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-6)

    def test_particle_static_starts_and_frame_are_stable(self):
        w, h = 96, 54
        base = np.full((h, w, 3), 100, dtype=np.float32)
        colors = [(120, 80, 60)] * 18
        targets = (np.linspace(4, w - 4, 18), np.linspace(4, h - 4, 18))

        with tempfile.TemporaryDirectory() as temp:
            module = load_legacy_module("render_wallpaper_particle.py", Path(temp))
            static = module.particle_static(base, w, h, len(colors))

            rng = np.random.default_rng(13)
            expected_x, expected_y = [], []
            for i in range(len(colors)):
                side = i % 4
                if side == 0:
                    expected_x.append(-0.25 * w)
                    expected_y.append(rng.uniform(0, h))
                elif side == 1:
                    expected_x.append(1.25 * w)
                    expected_y.append(rng.uniform(0, h))
                elif side == 2:
                    expected_x.append(rng.uniform(0, w))
                    expected_y.append(-0.25 * h)
                else:
                    expected_x.append(rng.uniform(0, w))
                    expected_y.append(1.25 * h)

            np.testing.assert_allclose(static["start_x"], expected_x)
            np.testing.assert_allclose(static["start_y"], expected_y)

            first = np.asarray(module.make_frame(base, colors, targets, 0.25, (w, h)))
            second = np.asarray(module.make_frame(base, colors, targets, 0.25, (w, h)))
            np.testing.assert_array_equal(first, second)
            self.assertEqual(first.shape, (h, w, 3))


if __name__ == "__main__":
    unittest.main()
