# -*- coding: utf-8 -*-
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from wallpaper_studio import tasks  # noqa: E402
from wallpaper_studio.tasks import (  # noqa: E402
    RenderTask, migrate_legacy_output_folder, organize_final_folder,
)

app = QApplication.instance() or QApplication([])


class FakeWorkerProcess:
    def __init__(self, command, stdout=None, stderr=None, env=None, cwd=None,
                 creationflags=None):
        self.returncode = 0
        job_path = Path(command[-1])
        job = json.loads(job_path.read_text(encoding="utf-8"))
        work_dir = Path(job["work_dir"])
        work_dir.mkdir(parents=True, exist_ok=True)
        (work_dir / "final.mp4").write_bytes(b"fake-video")
        (work_dir / "cover.jpg").write_bytes(b"fake-cover")
        (work_dir / "制作报告.json").write_text(
            json.dumps({"effect_name": "测试效果", "category": "测试分类"}, ensure_ascii=False),
            encoding="utf-8",
        )
        result = {
            "version": "0.3.3",
            "effect_name": "测试效果",
            "category": "测试分类",
            "video": {"duration": 8, "size_bytes": 10, "bitrate_bps": 1500},
            "cover": str(work_dir / "cover.jpg"),
        }
        payload = json.dumps(result, ensure_ascii=True)
        self.stdout = io.BytesIO(
            b"PROGRESS 100 \xe5\xae\x8c\xe6\x88\x90\n"
            + f"RESULT {payload}\n".encode("ascii")
        )

    def wait(self):
        return 0

    def poll(self):
        return 0

    def terminate(self):
        return None

    def kill(self):
        return None


class V033OutputCleanupTests(unittest.TestCase):
    def test_organize_final_folder_keeps_only_video_and_moves_artifacts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            final_dir = tmp / "成品_20261227-010203"
            archive_dir = tmp / "jobs" / "job-1"
            final_dir.mkdir()
            video = final_dir / "result.mp4"
            video.write_bytes(b"video")
            (final_dir / "制作报告.json").write_text("{}", encoding="utf-8")
            (final_dir / "制作过程.log").write_text("log", encoding="utf-8")
            (final_dir / "ffmpeg.log").write_text("", encoding="utf-8")
            (final_dir / "封面.jpg").write_bytes(b"cover")
            work = final_dir / ".work"
            work.mkdir()
            (work / "job.json").write_text("{}", encoding="utf-8")

            moved = organize_final_folder(final_dir, video, archive_dir)

            self.assertEqual([p.name for p in final_dir.iterdir()], ["result.mp4"])
            self.assertEqual(len(moved), 5)
            self.assertTrue((archive_dir / "output-folder" / "制作报告.json").exists())
            self.assertTrue((archive_dir / "output-folder" / "制作过程.log").exists())
            self.assertTrue((archive_dir / "output-folder" / "ffmpeg.log").exists())
            self.assertTrue((archive_dir / "output-folder" / "封面.jpg").exists())
            self.assertTrue((archive_dir / "output-folder" / ".work" / "job.json").exists())

    def test_migrate_legacy_folder_preserves_videos_and_archives_aux_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            output_root = tmp / "Videos" / "WallpaperMotionStudio"
            archive_root = tmp / "AppData" / "jobs"
            old_folder = output_root / "效果_图片_20261227-002940"
            old_folder.mkdir(parents=True)
            video = old_folder / "result.mp4"
            video.write_bytes(b"video")
            (old_folder / "制作报告.json").write_text("{}", encoding="utf-8")
            (old_folder / "ffmpeg.log").write_text("log", encoding="utf-8")
            (old_folder / "封面.jpg").write_bytes(b"cover")

            result = migrate_legacy_output_folder(
                output_root, archive_root, min_age_seconds=0
            )

            self.assertEqual(result["folders"], [old_folder.name])
            self.assertEqual([p for p in output_root.rglob("*") if p.is_file()], [video])
            self.assertTrue(old_folder.exists())
            self.assertEqual([p.name for p in old_folder.iterdir()], ["result.mp4"])
            self.assertTrue((archive_root / old_folder.name / "制作报告.json").exists())
            self.assertTrue((archive_root / old_folder.name / "ffmpeg.log").exists())
            self.assertTrue((archive_root / old_folder.name / "封面.jpg").exists())

    def test_migrate_skips_recent_and_active_folders(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            output_root = tmp / "Videos" / "WallpaperMotionStudio"
            archive_root = tmp / "AppData" / "jobs"
            output_root.mkdir(parents=True)

            recent_folder = output_root / "新任务_图片_20261227-010000"
            recent_folder.mkdir()
            (recent_folder / "ffmpeg.log").write_text("recent", encoding="utf-8")

            active_folder = output_root / "旧任务_图片_20261227-000000"
            active_folder.mkdir()
            work_dir = active_folder / ".work"
            work_dir.mkdir()
            (work_dir / "job.json").write_text("{}", encoding="utf-8")
            (active_folder / "ffmpeg.log").write_text("active", encoding="utf-8")
            old_time = time.time() - 3600
            os.utime(active_folder, (old_time, old_time))

            result = migrate_legacy_output_folder(output_root, archive_root)

            self.assertIn(recent_folder.name, result["skipped_recent"])
            self.assertIn(active_folder.name, result["skipped_active"])
            self.assertTrue((recent_folder / "ffmpeg.log").exists())
            self.assertTrue((active_folder / ".work" / "job.json").exists())
            self.assertTrue((active_folder / "ffmpeg.log").exists())
            self.assertEqual(result["moved"], [])

    def test_render_task_writes_only_video_to_output_and_archives_history(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            output_dir = tmp / "output"
            jobs_dir = tmp / "jobs"
            logs_dir = tmp / "logs"
            image = tmp / "source.png"
            image.write_bytes(b"image")
            effect = {"id": "test-effect", "name": "测试效果", "category": "测试分类"}
            captured = {}

            with patch.object(tasks, "jobs_dir", return_value=jobs_dir), \
                    patch.object(tasks, "logs_dir", return_value=logs_dir), \
                    patch.object(tasks, "append_history") as append_history, \
                    patch.object(tasks.subprocess, "Popen", FakeWorkerProcess):
                task = RenderTask(
                    "job-abc", str(image), effect, "1080p", str(output_dir)
                )
                task.succeeded.connect(
                    lambda job_id, result: captured.update(job_id=job_id, result=result)
                )
                task.run()

            self.assertEqual(captured["job_id"], "job-abc")
            result = captured["result"]
            final_dir = Path(result["folder"])
            self.assertEqual([p.name for p in final_dir.iterdir()],
                             [Path(result["output"]).name])
            self.assertTrue(Path(result["output"]).exists())
            self.assertTrue(Path(result["artifact_dir"]).is_dir())
            self.assertTrue(Path(result["report"]).exists())
            self.assertTrue(Path(result["cover"]).exists())
            self.assertTrue(Path(result["log"]).exists())
            self.assertTrue(Path(result["process_log"]).exists())
            self.assertTrue((Path(result["artifact_dir"]) / "制作报告-完整记录.json").exists())
            append_history.assert_called_once()
            self.assertEqual(append_history.call_args.args[0]["artifact_dir"],
                             result["artifact_dir"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
