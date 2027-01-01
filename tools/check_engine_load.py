# -*- coding: utf-8 -*-
"""只加载 26 个效果脚本并执行模块级初始化，不渲染视频。"""
from __future__ import annotations

import importlib.util
import shutil
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from wallpaper_studio.catalog import EFFECTS  # noqa: E402
from wallpaper_studio.legacy_worker import PREPARED_NAME, prepare_canvas, rewrite_script_paths  # noqa: E402

SOURCE_IMAGE = Path(r"J:\壁纸大全\wallpaper effects\微信图片_20241011190735_clear.png")
CHECK_ROOT = ROOT / "engine-check"


def main() -> int:
    if CHECK_ROOT.exists():
        shutil.rmtree(CHECK_ROOT)
    failures = []
    for index, effect in enumerate(EFFECTS, 1):
        eid = effect["id"]
        engine = effect["engine"]
        work = CHECK_ROOT / eid
        input_dir = work / "input"
        scripts_dir = work / "scripts"
        raw_out = work / "raw_out"
        build_dir = work / "build"
        frames_dir = work / "frames"
        qa_dir = work / "qa"
        logs_dir = work / "logs"
        for d in (input_dir, scripts_dir, raw_out, build_dir, frames_dir, qa_dir, logs_dir):
            d.mkdir(parents=True, exist_ok=True)
        native = engine.get("native_size") if engine.get("render_size") == "native720" else None
        w, h = native or [1280, 720]
        prepared = input_dir / PREPARED_NAME
        prepare_canvas(SOURCE_IMAGE, w, h, prepared)
        for py in (ROOT / "legacy_scripts").glob("*.py"):
            shutil.copy2(py, scripts_dir / py.name)
        values = {
            "input_dir": input_dir, "prepared": prepared, "raw_out": raw_out,
            "build_dir": build_dir, "frames_dir": frames_dir, "qa_dir": qa_dir,
            "logs_dir": logs_dir, "result_json": build_dir / "result.json",
            "scripts_dir": scripts_dir,
        }
        for py in scripts_dir.glob("*.py"):
            rewrite_script_paths(py, values, target_w=w, target_h=h,
                                render_size=engine.get("render_size", "target"),
                                native_size=native)
        script_path = scripts_dir / engine["script"]
        module_name = "check_" + eid.replace("-", "_")
        try:
            sys.path.insert(0, str(scripts_dir))
            spec = importlib.util.spec_from_file_location(module_name, script_path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)
            print(f"[{index:02d}/26] OK  {effect['name']}", flush=True)
        except Exception as exc:
            failures.append((effect["name"], traceback.format_exc()))
            print(f"[{index:02d}/26] FAIL {effect['name']}: {exc}", flush=True)
        finally:
            sys.path.pop(0)

    print(f"\nSUMMARY success={26 - len(failures)} failure={len(failures)}")
    for name, tb in failures:
        print("\n" + "=" * 80 + "\n" + name + "\n" + tb[-3000:])
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
