# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "legacy_scripts" / "render_multi_effect_ten_slow.py"


def load_module():
    spec = importlib.util.spec_from_file_location("v070_multi_effect_hotpath", SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载效果脚本：{SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    module.DURATION = 8.0
    module.SEGMENT = 8.0 / 3.0
    module.FADE = 1.0
    module.FRAMES_COUNT = 240
    return module


class MultiEffectHotpathCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_module()
        cls.size = (96, 54)
        rng = np.random.default_rng(70)
        cls.base = rng.normal(120, 20, size=(cls.size[1], cls.size[0], 3)).clip(0, 255).astype(np.float32)

    def test_coordinate_and_vignette_caches_reuse_static_arrays(self):
        first = self.module.coordinate_grids(*self.size)
        second = self.module.coordinate_grids(*self.size)
        self.assertIs(first, second)
        self.assertEqual(len(first), 4)

        mask_first = self.module.vignette_mask(*self.size)
        mask_second = self.module.vignette_mask(*self.size)
        self.assertIs(mask_first, mask_second)
        self.assertEqual(mask_first.shape, (self.size[1], self.size[0]))

    def test_base_image_is_converted_once_for_same_frame_base(self):
        first = self.module.base_uint8_image(self.base)
        second = self.module.base_uint8_image(self.base)
        self.assertIs(first, second)
        self.assertEqual(first.size, self.size)

    def test_particle_specs_are_deterministic_and_cached(self):
        first = self.module.particle_specs("petal", 1101, *self.size)
        second = self.module.particle_specs("petal", 1101, *self.size)
        self.assertIs(first, second)
        self.assertEqual(len(first), 56)
        self.assertEqual(first, self.module.particle_specs("petal", 1101, *self.size))

    def test_all_legacy_schedules_render_small_smoke_frames(self):
        for name, schedule, seed in self.module.VARIANTS:
            with self.subTest(name=name):
                image = self.module.render_frame(
                    self.base, schedule, seed, 2.0, self.size
                )
                self.assertEqual(image.size, self.size)
                self.assertEqual(image.mode, "RGB")


if __name__ == "__main__":
    unittest.main(verbosity=2)
