# -*- coding: utf-8 -*-
import json
import os
import sys
import traceback
from pathlib import Path


def _force_utf8_stdio() -> None:
    # 打包后的 worker 由 GUI 通过管道读取；显式统一输出编码，避免中文阶段信息按系统代码页输出。
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _run_legacy_worker() -> int:
    _force_utf8_stdio()
    from wallpaper_studio.legacy_worker import main as worker_main
    return worker_main()


def _run_hidden_self_test() -> int:
    output = os.environ.get("WMS_TEST_OUTPUT")
    image = os.environ.get("WMS_TEST_IMAGE")
    effect_id = os.environ.get("WMS_TEST_EFFECT", "parallax-depth-c")
    resolution = os.environ.get("WMS_TEST_RESOLUTION", "720p")
    if not output or not image:
        return 2

    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    # windowed EXE 直接重定向到文件，避免无控制台句柄导致 print 失败。
    stdout_log = (out / "self-test-stdout.log").open("w", encoding="utf-8", errors="replace")
    sys.stdout = stdout_log
    sys.stderr = stdout_log

    try:
        from wallpaper_studio.catalog import RESOLUTIONS, VERSION, get_effect
        from wallpaper_studio.legacy_worker import run_job

        work = out / "work"
        work.mkdir(parents=True, exist_ok=True)
        effect = get_effect(effect_id)
        job = {
            "version": VERSION,
            "image": image,
            "effect": effect,
            "resolution": RESOLUTIONS[resolution],
            "work_dir": str(work),
            "scripts_dir": str(Path(__file__).resolve().parent / "legacy_scripts"),
        }
        report = run_job(job)
        (out / "self-test-result.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return 0
    except Exception:
        (out / "self-test-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        return 1
    finally:
        stdout_log.flush()
        stdout_log.close()


if __name__ == "__main__":
    if "--legacy-worker" in sys.argv:
        raise SystemExit(_run_legacy_worker())
    if "--self-test" in sys.argv:
        raise SystemExit(_run_hidden_self_test())

    from wallpaper_studio.native_splash import show_splash

    splash = show_splash()
    try:
        from wallpaper_studio.app import main

        exit_code = main(splash)
    except BaseException:
        if splash is not None:
            splash.close()
        raise
    raise SystemExit(exit_code)
