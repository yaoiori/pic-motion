# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from wallpaper_studio import legacy_worker, motion_qc


class MotionPrimitiveTests(unittest.TestCase):
    def test_closed_loop_cycles_round_to_integer(self):
        self.assertEqual(motion_qc.closed_loop_cycles(5.0, 1.2, 1.0), 6)
        self.assertEqual(motion_qc.closed_loop_cycles(8.0, 0.5, 1.0), 4)
        self.assertEqual(motion_qc.closed_loop_cycles(0.0, 1.0), 1)

    def test_periodic_phase_wraps_at_frame_count(self):
        phase0 = motion_qc.periodic_phase(0, 150, cycles=2)
        phase_end = motion_qc.periodic_phase(150, 150, cycles=2)
        phase_mid = motion_qc.periodic_phase(75, 150, cycles=2)

        self.assertAlmostEqual(phase0, 0.0, places=9)
        self.assertAlmostEqual(phase_end, phase0, places=9)
        self.assertAlmostEqual(float(np.sin(phase_mid)), 0.0, places=6)
        self.assertGreater(phase_mid, 0.0)

    def test_soft_ellipse_mask_has_opaque_center_and_empty_corner(self):
        mask = motion_qc.soft_ellipse_mask(120, 160, feather=0.2)
        self.assertEqual(mask.shape, (120, 160))
        self.assertEqual(mask.dtype, np.float32)
        self.assertGreater(mask[60, 80], 0.99)
        self.assertLess(mask[2, 2], 0.01)
        self.assertTrue(np.all((mask >= 0.0) & (mask <= 1.0)))

    def test_blend_with_mask_broadcasts_single_channel(self):
        base = np.zeros((4, 4, 3), dtype=np.uint8)
        effect = np.full((4, 4, 3), 255, dtype=np.uint8)
        mask = np.zeros((4, 4), dtype=np.float32)
        mask[1:3, 1:3] = 1.0
        blended = motion_qc.blend_with_mask(base, effect, mask)
        self.assertEqual(blended.shape, (4, 4, 3))
        self.assertEqual(int(blended[0, 0, 0]), 0)
        self.assertEqual(int(blended[1, 1, 0]), 255)

    def test_particle_positions_wrap_around_screen(self):
        x, y = motion_qc.wrap_positions(101.0, -3.0, 100.0, 80.0)
        self.assertAlmostEqual(x, 1.0)
        self.assertAlmostEqual(y, 77.0)

        xs, ys = motion_qc.wrap_positions(
            np.array([99.0, 100.0]),
            np.array([0.0, 80.0]),
            100.0,
            80.0,
            velocity_x=2.0,
            velocity_y=3.0,
            dt=1.0,
        )
        np.testing.assert_allclose(xs, [1.0, 2.0])
        np.testing.assert_allclose(ys, [3.0, 3.0])

    def test_qc_sample_size_keeps_four_by_three_aspect(self):
        self.assertEqual(motion_qc.qc_sample_size({"width": 1920, "height": 1080}), (320, 180))
        self.assertEqual(motion_qc.qc_sample_size({"width": 1440, "height": 1080}), (240, 180))
        self.assertEqual(motion_qc.qc_sample_size(None), (320, 180))


class MotionMetricsTests(unittest.TestCase):
    def test_static_frames_have_zero_motion_and_unknown_closure_ratio(self):
        frames = np.full((8, 24, 32), 128, dtype=np.uint8)
        report = motion_qc.metrics_from_gray_frames(frames)

        self.assertTrue(report["available"])
        self.assertEqual(report["decoded_frames"], 8)
        self.assertEqual(report["motion_mad_mean"], 0.0)
        self.assertEqual(report["boundary_first_last_mad"], 0.0)
        self.assertIsNone(report["closure_ratio"])
        self.assertEqual(report["advisory_boundary_status"], "very_low_motion")

    def test_closed_loop_frames_have_low_boundary_difference(self):
        frames = np.zeros((12, 24, 32), dtype=np.uint8)
        for index in range(1, 11):
            frames[index, 4:20, 4 + index:12 + index] = 220
        frames[-1] = frames[0]

        report = motion_qc.metrics_from_gray_frames(frames)
        self.assertGreater(report["motion_mad_mean"], 0.0)
        self.assertEqual(report["boundary_first_last_mad"], 0.0)
        self.assertEqual(report["closure_ratio"], 0.0)
        self.assertEqual(report["advisory_boundary_status"], "boundary_close")

    def test_safe_analyze_missing_file_returns_report_not_exception(self):
        report = motion_qc.analyze_video_safe(Path("definitely-missing-video.mp4"))
        self.assertFalse(report["available"])
        self.assertIn("error", report)


class WorkerMotionQcIntegrationTests(unittest.TestCase):
    def test_run_job_attaches_motion_qc_to_report(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            work_dir = root / "work"
            source_scripts = root / "source-scripts"
            source_scripts.mkdir(parents=True)
            (source_scripts / "fake_engine.py").write_text(
                "from pathlib import Path\n"
                "def main():\n"
                "    out = Path(__file__).resolve().parent.parent / 'raw_out' / 'fake-effect.mp4'\n"
                "    out.parent.mkdir(parents=True, exist_ok=True)\n"
                "    out.write_bytes(b'fake-mp4')\n",
                encoding="utf-8",
            )

            job = {
                "id": "test-v051",
                "version": "0.51",
                "image": str(root / "source.png"),
                "work_dir": str(work_dir),
                "scripts_dir": str(source_scripts),
                "fit_mode": "cover",
                "effect": {
                    "id": "test-v051-effect",
                    "name": "测试效果",
                    "category": "测试分类",
                    "duration": 1.0,
                    "fps": 30,
                    "engine": {
                        "script": "fake_engine.py",
                        "adapter": "particle_main",
                        "output_match": "fake-effect",
                        "render_size": "target",
                    },
                },
                "resolution": {
                    "width": 1280,
                    "height": 720,
                    "bitrate_kbps": 1100,
                    "floor_kbps": 1000,
                },
            }
            qc_report = {"available": True, "decoded_frames": 30, "motion_mad_mean": 0.42}
            original_image_save = Image.Image.save
            original_progress_state = dict(legacy_worker._PROGRESS_STATE)
            module_name = "legacy_engine_test_v051_effect"
            original_module = sys.modules.get(module_name)

            try:
                with (
                    mock.patch.object(legacy_worker, "prepare_canvas"),
                    mock.patch.object(legacy_worker, "resolve_encoder_availability", return_value=(True, False)),
                    mock.patch.object(legacy_worker, "install_subprocess_patch"),
                    mock.patch.object(legacy_worker, "final_gate", return_value={"codec": "hevc", "tag": "hvc1"}),
                    mock.patch.object(legacy_worker, "make_cover"),
                    mock.patch.object(legacy_worker, "analyze_video_safe", return_value=qc_report) as analyze_qc,
                    mock.patch.object(legacy_worker, "emit_progress"),
                ):
                    report = legacy_worker.run_job(job)

                self.assertEqual(report["version"], "0.51")
                self.assertEqual(report["motion_qc"], qc_report)
                analyze_qc.assert_called_once()
                args, _kwargs = analyze_qc.call_args
                self.assertTrue(str(args[0]).endswith("final.mp4"))
                self.assertEqual((args[1], args[2]), (320, 180))
                self.assertTrue((work_dir / "制作报告.json").is_file())
            finally:
                Image.Image.save = original_image_save
                legacy_worker._PROGRESS_STATE.clear()
                legacy_worker._PROGRESS_STATE.update(original_progress_state)
                sys.path[:] = [path for path in sys.path if Path(path or ".").resolve() != source_scripts.resolve()]
                if original_module is None:
                    sys.modules.pop(module_name, None)
                else:
                    sys.modules[module_name] = original_module


if __name__ == "__main__":
    unittest.main(verbosity=2)
