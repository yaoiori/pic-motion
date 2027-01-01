# -*- coding: utf-8 -*-
"""v0.3.3 端到端验证：真实渲染一个最短效果，核对成品目录只保留视频。"""
from __future__ import annotations

import json
import sys
import time
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from wallpaper_studio import tasks
from wallpaper_studio.catalog import EFFECTS_BY_ID
from wallpaper_studio.tasks import RenderTask


def main() -> int:
    image = Path(sys.argv[1]).resolve()
    output_root = Path(sys.argv[2]).resolve()
    archive_root = output_root / "_history"
    logs_root = output_root / "_logs"
    output_root.mkdir(parents=True, exist_ok=True)
    archive_root.mkdir(parents=True, exist_ok=True)
    logs_root.mkdir(parents=True, exist_ok=True)

    # 验证脚本自包含，不写入用户真实 AppData 历史和 history.json。
    tasks.jobs_dir = lambda: archive_root
    tasks.logs_dir = lambda: logs_root
    tasks.append_history = lambda record: None

    app = QApplication.instance() or QApplication([])
    effect = deepcopy(EFFECTS_BY_ID["radial-shatter-2x"])
    task = RenderTask("e2e-v033", str(image), effect, "720p", str(output_root))
    captured: dict = {}
    failed: dict = {}
    task.succeeded.connect(lambda job_id, result: captured.update(job_id=job_id, result=result))
    task.failed.connect(lambda job_id, error: failed.update(job_id=job_id, error=error))

    started = time.time()
    task.run()
    elapsed = time.time() - started

    if failed:
        print(json.dumps({"ok": False, "failed": failed}, ensure_ascii=False, indent=2))
        return 1

    result = captured["result"]
    final_dir = Path(result["folder"])
    final_files = sorted(path.name for path in final_dir.iterdir())
    archive_dir = Path(result["artifact_dir"])
    checks = {
        "ok": final_files == [Path(result["output"]).name],
        "elapsed_seconds": round(elapsed, 1),
        "final_dir": str(final_dir),
        "final_files": final_files,
        "output_exists": Path(result["output"]).exists(),
        "archive_dir": str(archive_dir),
        "report_exists": Path(result["report"]).exists(),
        "cover_exists": Path(result["cover"]).exists(),
        "log_exists": Path(result["log"]).exists(),
        "process_log_exists": Path(result["process_log"]).exists(),
        "archive_files": sorted(path.name for path in archive_dir.iterdir()),
    }
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    return 0 if checks["ok"] and all(checks[k] for k in (
        "output_exists", "report_exists", "cover_exists", "log_exists", "process_log_exists"
    )) else 2


if __name__ == "__main__":
    raise SystemExit(main())
