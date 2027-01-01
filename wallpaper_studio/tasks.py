# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from .app_paths import jobs_dir, logs_dir
from .catalog import RESOLUTIONS, VERSION
from .image_fit import FIT_COVER, normalize_fit_mode
from .media_tools import app_root, binary_signature, ffmpeg_path, ffprobe_path
from .store import append_history
from .windowless import install_windowless_subprocess

install_windowless_subprocess()

NO_WINDOW = 0x08000000 | 0x00000200
VIDEO_SUFFIXES = {".mp4", ".mkv", ".mov", ".webm", ".m4v", ".avi"}
OUTPUT_FOLDER_RE = re.compile(r"_\d{8}-\d{6}$")


def decode_process_line(raw: bytes | str) -> str:
    """解码子进程输出；优先 UTF-8，兼容旧 worker 在中文 Windows 上的 GB18030 输出。"""
    if isinstance(raw, str):
        return raw
    for encoding in ("utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def friendly_stage(stage: str) -> str:
    """把内部渲染/编码阶段转换成普通用户能看懂的进度文案。"""
    text = str(stage or "").strip()
    frame_match = re.search(r"(\d+)\s*/\s*(\d+)", text)
    if text.startswith("渲染动画帧") and frame_match:
        return f"正在制作动画（{frame_match.group(1)}/{frame_match.group(2)}）"

    mapping = {
        "准备图片与画布": "正在准备图片",
        "启动渲染进程": "正在准备制作环境",
        "检测 GPU 编码环境": "正在准备制作环境",
        "加载效果引擎": "正在加载效果",
        "开始渲染动画": "正在制作动画",
        "成片已生成，正在执行软件门禁": "正在检查成片",
        "定位成片并执行真实门禁": "正在检查成片",
        "完成": "正在完成",
    }
    for prefix, friendly in mapping.items():
        if text.startswith(prefix):
            return friendly

    internal_keywords = ("GPU", "编码", "门禁", "ffmpeg", "ffprobe", "NVENC", "x265")
    if any(keyword.lower() in text.lower() for keyword in internal_keywords):
        return "正在制作，请稍候"
    return text or "处理中"


def friendly_error(error: str) -> str:
    """界面只展示简短结果；完整技术原因保留在任务日志中。"""
    text = str(error or "")
    technical_keywords = (
        "码率", "编码", "HEVC", "hvc1", "音轨", "分辨率", "时长",
        "解码", "ffmpeg", "ffprobe", "NVENC", "x265", "视频流",
    )
    if any(keyword.lower() in text.lower() for keyword in technical_keywords):
        return "成片未通过质量检查，详细原因已写入任务日志。"
    if "渲染" in text or "进程" in text or "启动" in text or "收尾" in text:
        return "制作过程中出现问题，详细原因已写入任务日志。"
    return "制作失败，详细原因已写入任务日志。"


def safe_name(text: str, limit: int = 80) -> str:
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(text)).strip().strip(".")
    text = re.sub(r"\s+", " ", text)
    return (text or "wallpaper").strip()[:limit]


def estimate_task_seconds(effect: dict, resolution_key: str, resolution: dict) -> tuple[float, float]:
    """根据帧数、画布像素和本机近期渲染经验给出保守估算。

    返回 ``(总耗时估算, 动画帧渲染估算)``；估算只用于界面提示，不参与制作门禁。
    """
    duration = float(effect.get("duration") or 8.0)
    fps = int(effect.get("fps") or 30)
    frames = max(1, int(round(duration * fps)))

    # 历史 16:9 效果常以 720p 原生引擎渲染，再由 FFmpeg 放大到 1080p 成品；
    # 但 4:3 成品会把引擎画布强制改写为最终 4:3 尺寸，不能沿用 catalog 里的 16:9 native_size。
    engine = effect.get("engine") or {}
    native_size = engine.get("native_size")
    render_size = engine.get("render_size")
    output_width = int(resolution.get("width") or 1280)
    output_height = int(resolution.get("height") or 720)
    output_aspect = output_width / max(1, output_height)
    is_4x3_output = (
        resolution.get("aspect_ratio") == "4:3"
        or math.isclose(output_aspect, 4.0 / 3.0, rel_tol=1e-6)
    )
    if is_4x3_output:
        width, height = output_width, output_height
    elif render_size == "native720" and isinstance(native_size, (list, tuple)) and len(native_size) == 2:
        width, height = int(native_size[0]), int(native_size[1])
    else:
        width, height = output_width, output_height
    pixel_factor = max(0.85, (width * height) / (1280 * 720))

    # 2026-12-28 对协调六版做了扫光数组复用、光效合成原地化、2x 层缩放和柔边模糊降分辨率优化。
    # 完整 8 秒/480 帧任务（含脚本内编码、质检和 1080p 输出）优化后实测总耗时约 126 秒、
    # render_adapter 约 122 秒；考虑不同变体和机器负载，估算取 0.34 秒/帧。其他历史引擎仍取保守值。
    optimized_scripts = {"render_coordinated_six.py"}
    if engine.get("script") in optimized_scripts:
        per_frame = 0.34 * pixel_factor
    else:
        per_frame = 0.50 * pixel_factor
    if render_size != "native720" and resolution_key.startswith("1080p") and resolution.get("aspect_ratio") != "4:3":
        per_frame *= 1.08
    render_seconds = frames * per_frame
    overhead_seconds = 24.0 + min(30.0, duration * 1.5)
    total_seconds = max(45.0, render_seconds + overhead_seconds)
    return total_seconds, render_seconds


def unique_path(dest_dir: Path, name: str) -> Path:
    """在归档目录中生成不覆盖旧记录的目标路径。"""
    dest_dir.mkdir(parents=True, exist_ok=True)
    candidate = dest_dir / name
    if not candidate.exists():
        return candidate
    stem = Path(name).stem
    suffix = Path(name).suffix
    for index in range(1, 10000):
        candidate = dest_dir / f"{stem}-{index}{suffix}"
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"无法为 {name} 生成不冲突的归档文件名")


def move_to_archive(source: Path, archive_dir: Path, subdir: str = "output-folder") -> Path | None:
    source = Path(source)
    if not source.exists():
        return None
    target = unique_path(Path(archive_dir) / subdir, source.name)
    source_drive = os.path.splitdrive(str(source.resolve()))[0].lower()
    target_drive = os.path.splitdrive(str(target.resolve()))[0].lower()
    try:
        if source_drive == target_drive:
            # 同盘优先原子重命名；被占用时直接失败，避免复制出不完整的归档副本。
            os.rename(source, target)
        else:
            shutil.move(str(source), str(target))
    except Exception:
        # 跨盘复制失败时，清理本次刚创建的不完整目标；源文件仍保留在原位置。
        if target.exists():
            if target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
            else:
                try:
                    target.unlink()
                except OSError:
                    pass
        raise
    return target


def organize_final_folder(final_dir: Path, keep_file: Path | None, archive_dir: Path) -> list[str]:
    """成品文件夹只保留最终视频；其余文件移动到本机历史归档目录。"""
    final_dir = Path(final_dir)
    if not final_dir.exists():
        return []

    keep_resolved = Path(keep_file).resolve() if keep_file else None
    moved: list[str] = []
    for child in list(final_dir.iterdir()):
        try:
            if keep_resolved is not None and child.resolve() == keep_resolved:
                continue
            target = move_to_archive(child, archive_dir)
            if target is not None:
                moved.append(str(target))
        except Exception:
            # 归档失败不能掩盖制作结果；残留文件仍可在日志目录排查。
            pass
    return moved


def remove_empty_folder(path: Path) -> bool:
    try:
        Path(path).rmdir()
        return True
    except OSError:
        return False


def migrate_legacy_output_folder(output_root: str | Path,
                                 archive_root: str | Path | None = None,
                                 min_age_seconds: float = 600.0) -> dict:
    """迁移旧版成品目录中的日志、报告、封面和临时目录，视频保留在原位。

    启动整理只处理足够旧、且没有活动工作目录的任务文件夹，避免与刚启动或
    仍在运行的制作任务竞争文件。
    """
    output_root = Path(output_root)
    result = {
        "output_root": str(output_root),
        "folders": [],
        "moved": [],
        "errors": [],
        "skipped_recent": [],
        "skipped_active": [],
    }
    if not output_root.exists() or not output_root.is_dir():
        return result

    archive_root = Path(archive_root) if archive_root else jobs_dir() / "legacy-output-migration"
    now = time.time()
    for folder in sorted(output_root.iterdir()):
        if not folder.is_dir() or not OUTPUT_FOLDER_RE.search(folder.name):
            continue
        try:
            folder_age = now - folder.stat().st_mtime
        except OSError:
            folder_age = 0.0
        if folder_age < min_age_seconds:
            result["skipped_recent"].append(folder.name)
            continue
        # 旧版 worker 的临时工作目录位于成品文件夹内；它存在时说明任务可能尚未结束。
        if (folder / ".work").exists():
            result["skipped_active"].append(folder.name)
            continue

        result["folders"].append(folder.name)
        for child in list(folder.iterdir()):
            if child.is_file() and child.suffix.lower() in VIDEO_SUFFIXES:
                continue
            try:
                target = move_to_archive(child, archive_root, subdir=folder.name)
                if target is not None:
                    result["moved"].append(str(target))
            except Exception as exc:
                # 正在制作或被占用的目录保留到下次启动再整理，不能阻塞其他历史目录。
                result["errors"].append(f"{child}: {type(exc).__name__}: {exc}")
        remove_empty_folder(folder)
    return result


def warm_render_environment() -> dict:
    """在用户选择效果/进入队列时后台预热 FFmpeg 与编码器探测。

    预热结果只在当前程序会话内传给下一个 worker；worker 仍会校验可执行文件签名，
    避免把旧机器状态或被替换的 FFmpeg 二进制误当成可用环境。
    """
    started = time.time()
    try:
        ffmpeg_exe = ffmpeg_path()
        ffprobe_exe = ffprobe_path()
        ffmpeg_sig = binary_signature(ffmpeg_exe)
        ffprobe_sig = binary_signature(ffprobe_exe)

        for executable in (ffmpeg_exe, ffprobe_exe):
            subprocess.run(
                [executable, "-version"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=NO_WINDOW,
                timeout=8,
                check=False,
            )

        # 延迟导入：避免主窗口启动阶段加载 PIL 等渲染依赖。
        from . import legacy_worker

        nvenc_available = bool(legacy_worker.probe_nvenc())
        libx265_available = bool(legacy_worker.probe_libx265())
        return {
            "available": True,
            "nvenc": nvenc_available,
            "libx265": libx265_available,
            "ffmpeg_path": ffmpeg_exe,
            "ffprobe_path": ffprobe_exe,
            "ffmpeg_signature": ffmpeg_sig,
            "ffprobe_signature": ffprobe_sig,
            "created_at_epoch": time.time(),
            "warmup_seconds": round(time.time() - started, 3),
        }
    except Exception as exc:
        return {
            "available": False,
            "error": f"{type(exc).__name__}: {exc}",
            "created_at_epoch": time.time(),
        }


class RenderWarmup(QObject):
    warmed = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._result: dict | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            if self._result is not None:
                return
            if self._thread is not None and self._thread.is_alive():
                return
            thread = threading.Thread(
                target=self._run,
                name="pic-motion-render-warmup",
                daemon=True,
            )
            self._thread = thread
        thread.start()

    def hint(self) -> dict | None:
        with self._lock:
            result = dict(self._result) if self._result else None
        if result and result.get("available"):
            return result
        return None

    def _run(self) -> None:
        result = warm_render_environment()
        with self._lock:
            self._result = result
        try:
            self.warmed.emit(result)
        except RuntimeError:
            # 窗口关闭后后台线程无需再通知界面。
            pass


class RenderTask(QThread):
    progress = Signal(str, int, str)
    succeeded = Signal(str, dict)
    failed = Signal(str, str)
    canceled = Signal(str)

    def __init__(self, job_id: str, image_path: str, effect: dict, resolution_key: str,
                 output_dir: str, keep_temp: bool = False, parent=None,
                 fit_mode: str = FIT_COVER, encoder_hint: dict | None = None):
        super().__init__(parent)
        self.job_id = job_id
        self.image_path = Path(image_path)
        self.effect = effect
        self.resolution_key = resolution_key
        self.resolution = RESOLUTIONS[resolution_key]
        self.output_dir = Path(output_dir)
        self.keep_temp = keep_temp
        self.fit_mode = normalize_fit_mode(fit_mode)
        self.encoder_hint = dict(encoder_hint) if isinstance(encoder_hint, dict) else None
        self._process: subprocess.Popen | None = None
        self._cancel_requested = False

    def _command(self, job_file: Path) -> list[str]:
        if getattr(sys, "frozen", False):
            return [sys.executable, "--legacy-worker", "--job", str(job_file)]
        root = app_root()
        return [sys.executable, "-m", "wallpaper_studio.legacy_worker", "--job", str(job_file)]

    def run(self) -> None:
        if self._cancel_requested:
            self.canceled.emit(self.job_id)
            return

        timestamp = time.strftime("%Y%m%d-%H%M%S")
        image_stem = safe_name(self.image_path.stem, 50)
        effect_name = safe_name(self.effect["name"], 42)
        final_dir = self.output_dir / f"{effect_name}_{image_stem}_{timestamp}"
        final_dir.mkdir(parents=True, exist_ok=True)

        # 成品目录只放最终视频；任务工作目录、报告、封面和日志统一放入本机历史目录。
        artifact_dir = jobs_dir() / f"{timestamp}_{self.job_id}"
        artifact_dir.mkdir(parents=True, exist_ok=True)
        work_dir = artifact_dir / "work"
        work_dir.mkdir(parents=True, exist_ok=True)
        job_file = work_dir / "job.json"
        log_path = artifact_dir / "ffmpeg.log"
        process_log_path = artifact_dir / "制作过程.log"

        job = {
            "version": VERSION,
            "image": str(self.image_path.resolve()),
            "effect": self.effect,
            "resolution": self.resolution,
            "fit_mode": self.fit_mode,
            "work_dir": str(work_dir),
            "scripts_dir": str(app_root() / "legacy_scripts"),
            "encoder_hint": self.encoder_hint or {},
        }
        job_file.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")

        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        cwd = None if getattr(sys, "frozen", False) else str(app_root())

        result_report: dict | None = None
        error_text = ""
        try:
            with log_path.open("w", encoding="utf-8", errors="replace") as err_log, \
                    process_log_path.open("w", encoding="utf-8", errors="replace") as out_log:
                self._process = subprocess.Popen(
                    self._command(job_file),
                    stdout=subprocess.PIPE,
                    stderr=err_log,
                    env=env,
                    cwd=cwd,
                    creationflags=NO_WINDOW,
                )
                assert self._process.stdout is not None
                if self._cancel_requested:
                    self.cancel()
                for raw_line in self._process.stdout:
                    line = decode_process_line(raw_line)
                    out_log.write(line)
                    out_log.flush()
                    line = line.strip()
                    if line.startswith("PROGRESS "):
                        try:
                            payload = json.loads(line[len("PROGRESS "):])
                            self.progress.emit(
                                self.job_id,
                                int(payload.get("percent", 0)),
                                friendly_stage(str(payload.get("stage", "处理中"))),
                            )
                        except Exception:
                            pass
                    elif line.startswith("RESULT "):
                        try:
                            result_report = json.loads(line[len("RESULT "):])
                        except Exception:
                            pass
                    elif line.startswith("ERROR "):
                        try:
                            payload = json.loads(line[len("ERROR "):])
                            error_text = payload.get("error", "未知渲染错误")
                        except Exception:
                            error_text = line
                returncode = self._process.wait()

            central_log_dir = logs_dir()
            for source_log, label in (
                (log_path, "ffmpeg.log"),
                (process_log_path, "制作过程.log"),
            ):
                try:
                    if source_log.exists():
                        shutil.copy2(source_log, central_log_dir / f"{timestamp}_{self.job_id}_{label}")
                        shutil.copy2(source_log, central_log_dir / f"latest-{label}")
                except Exception:
                    pass

            if returncode != 0 or result_report is None:
                organize_final_folder(final_dir, None, artifact_dir)
                remove_empty_folder(final_dir)
                if self._cancel_requested:
                    self.canceled.emit(self.job_id)
                    return
                tail = ""
                try:
                    tail = log_path.read_text(encoding="utf-8", errors="replace")[-3000:]
                except Exception:
                    pass
                message = error_text or f"渲染进程退出码 {returncode}"
                if tail:
                    message += "\n\n日志末尾：\n" + tail
                self.failed.emit(self.job_id, message)
                return

            video_meta = result_report.get("video", {})
            final_name = f"{image_stem}__{effect_name}__{self.resolution_key}.mp4"
            final_video = final_dir / final_name
            shutil.copy2(work_dir / "final.mp4", final_video)

            # 报告、封面、任务参数和完整技术记录只进入本机历史归档，不放进成品目录。
            worker_report_src = work_dir / "制作报告.json"
            worker_report_archive = artifact_dir / "制作报告-完整记录.json"
            if worker_report_src.exists():
                shutil.copy2(worker_report_src, worker_report_archive)

            cover_src = Path(result_report.get("cover", work_dir / "cover.jpg"))
            cover_archive = artifact_dir / "封面.jpg"
            if cover_src.exists():
                shutil.copy2(cover_src, cover_archive)

            job_archive = artifact_dir / "任务参数.json"
            shutil.copy2(job_file, job_archive)

            user_report = {
                "软件名称": "图片动效 pic-motion",
                "版本": result_report.get("version", VERSION),
                "效果名称": result_report.get("effect_name", self.effect["name"]),
                "分类": result_report.get("category", self.effect["category"]),
                "输出分辨率": self.resolution_key,
                "时长约秒": video_meta.get("duration"),
                "文件大小字节": video_meta.get("size_bytes"),
                "源图片": str(self.image_path),
                "成品文件": str(final_video),
                "成品文件夹": str(final_dir),
                "历史记录目录": str(artifact_dir),
                "完成时间": time.strftime("%Y-%m-%d %H:%M:%S"),
                "说明": "成品文件夹仅保留最终视频；制作报告、封面和日志已归档到本机历史记录目录。",
            }
            report_archive = artifact_dir / "制作报告.json"
            report_archive.write_text(
                json.dumps(user_report, ensure_ascii=False, indent=2), encoding="utf-8"
            )

            # 兜底整理：即使旧流程或外部脚本在成品目录留下辅助文件，也移动到历史目录。
            organize_final_folder(final_dir, final_video, artifact_dir)

            result_report["output"] = str(final_video)
            result_report["folder"] = str(final_dir)
            result_report["artifact_dir"] = str(artifact_dir)
            result_report["report"] = str(report_archive)
            result_report["log"] = str(log_path)
            result_report["process_log"] = str(process_log_path)
            result_report["cover"] = str(cover_archive) if cover_archive.exists() else None
            result_report["resolution_key"] = self.resolution_key
            result_report["source_image"] = str(self.image_path)

            append_history({
                "job_id": self.job_id,
                "effect_id": self.effect["id"],
                "effect_name": self.effect["name"],
                "category": self.effect["category"],
                "source_image": str(self.image_path),
                "output": str(final_video),
                "folder": str(final_dir),
                "artifact_dir": str(artifact_dir),
                "report": str(report_archive),
                "cover": result_report["cover"],
                "resolution": self.resolution_key,
                "duration": video_meta.get("duration"),
                "bitrate_bps": video_meta.get("bitrate_bps"),
                "size_bytes": video_meta.get("size_bytes"),
                "status": "success",
            })
            if not self.keep_temp:
                shutil.rmtree(work_dir, ignore_errors=True)
            self.succeeded.emit(self.job_id, result_report)
        except Exception as exc:
            if "artifact_dir" in locals() and "final_dir" in locals():
                organize_final_folder(final_dir, None, artifact_dir)
                remove_empty_folder(final_dir)
            self.failed.emit(self.job_id, f"任务启动或收尾失败：{exc}")

    def cancel(self) -> None:
        process = self._process
        if not process or process.poll() is not None:
            return
        self._cancel_requested = True
        pid = process.pid
        try:
            # /T 同时结束 legacy worker 拉起的 FFmpeg/FFprobe，避免留下子进程。
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=NO_WINDOW,
                timeout=10,
                check=False,
            )
        except Exception:
            try:
                process.terminate()
            except Exception:
                pass


class TaskQueue(QObject):
    queue_changed = Signal()
    task_progress = Signal(str, int, str)
    task_succeeded = Signal(str, dict)
    task_failed = Signal(str, str)
    all_finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items: list[dict] = []
        self.current: RenderTask | None = None
        self._active_job_id: str | None = None
        self.paused = False
        self._duration_samples: dict[str, list[float]] = {}
        self.warmup = RenderWarmup(self)
        # 子进程可能长时间不回传帧进度（例如直接通过管道写 FFmpeg）。
        # 主线程每秒做一次心跳，只更新已用/剩余时间；没有真实帧事件时不伪造百分比。
        self._heartbeat_timer = QTimer(self)
        self._heartbeat_timer.setInterval(1000)
        self._heartbeat_timer.timeout.connect(self._heartbeat)
        self._heartbeat_timer.start()

    def enqueue(self, image_paths: list[str], effect: dict, resolution_key: str,
                output_dir: str, keep_temp: bool = False, mode: str = "single",
                fit_mode: str = FIT_COVER) -> list[str]:
        ids = []
        normalized_fit_mode = normalize_fit_mode(fit_mode)
        resolution = RESOLUTIONS.get(resolution_key, RESOLUTIONS["1080p"])
        estimated_total, estimated_render = estimate_task_seconds(
            effect, resolution_key, resolution
        )
        for image in image_paths:
            job_id = uuid.uuid4().hex[:10]
            self.items.append({
                "job_id": job_id,
                "image": image,
                "effect": effect,
                "resolution": resolution_key,
                "output_dir": output_dir,
                "keep_temp": keep_temp,
                "mode": "batch" if mode == "batch" else "single",
                "fit_mode": normalized_fit_mode,
                "status": "等待中",
                "percent": 0,
                "reported_percent": 0,
                "busy": False,
                "stage": "排队中",
                "started_at": None,
                "last_progress_at": None,
                "gate_started_at": None,
                "elapsed_seconds": 0.0,
                "eta_seconds": None,
                "estimated_seconds": estimated_total,
                "estimated_render_seconds": estimated_render,
                "result": None,
                "error": "",
            })
            ids.append(job_id)
        self.queue_changed.emit()
        self._start_next()
        return ids

    def _find(self, job_id: str) -> dict | None:
        return next((item for item in self.items if item["job_id"] == job_id), None)

    def _start_next(self) -> None:
        if self.current is not None or self.paused:
            return
        pending = next((item for item in self.items if item["status"] == "等待中"), None)
        if pending is None:
            self.all_finished.emit()
            return
        now = time.monotonic()
        pending["status"] = "制作中"
        pending["stage"] = "正在准备制作环境"
        pending["percent"] = 0
        pending["reported_percent"] = 0
        pending["busy"] = True
        pending["started_at"] = now
        pending["last_progress_at"] = now
        pending["gate_started_at"] = None
        pending["elapsed_seconds"] = 0.0
        pending["eta_seconds"] = pending.get("estimated_seconds")
        sample_key = f"{pending['effect'].get('id')}:{pending['resolution']}"
        samples = self._duration_samples.get(sample_key)
        if samples:
            sample_total = statistics.median(samples[-5:])
            pending["estimated_seconds"] = sample_total
            pending["estimated_render_seconds"] = max(30.0, sample_total - 24.0)
            pending["eta_seconds"] = sample_total
        self._active_job_id = pending["job_id"]
        self.queue_changed.emit()

        task = RenderTask(
            pending["job_id"], pending["image"], pending["effect"],
            pending["resolution"], pending["output_dir"], pending["keep_temp"],
            fit_mode=pending.get("fit_mode", FIT_COVER),
            encoder_hint=self.warmup.hint(),
        )
        self.current = task
        task.progress.connect(self._on_progress)
        task.succeeded.connect(self._on_succeeded)
        task.failed.connect(self._on_failed)
        task.canceled.connect(self._on_canceled)
        task.finished.connect(self._on_finished)
        task.start()

    def _on_progress(self, job_id: str, percent: int, stage: str) -> None:
        item = self._find(job_id)
        if item:
            now = time.monotonic()
            incoming = max(0, min(100, int(percent)))
            reported = max(int(item.get("reported_percent", 0)), incoming)
            item["reported_percent"] = reported
            item["percent"] = max(int(item.get("percent", 0)), reported)
            item["stage"] = stage
            item["last_progress_at"] = now
            if stage.startswith("正在制作动画（") or stage.startswith("正在检查成片"):
                item["busy"] = False
            elif reported < 12:
                # 2/5/8/10% 是启动阶段标记，不是实际帧完成度；保留不确定进度条。
                item["busy"] = True
            if reported >= 96 and item.get("gate_started_at") is None:
                item["gate_started_at"] = now
            self.queue_changed.emit()
        self.task_progress.emit(job_id, percent, stage)

    def _heartbeat(self) -> None:
        item = next((candidate for candidate in self.items if candidate["status"] == "制作中"), None)
        if item is None or item.get("started_at") is None:
            return

        now = time.monotonic()
        elapsed = max(0.0, now - float(item["started_at"]))
        item["elapsed_seconds"] = elapsed
        reported = int(item.get("reported_percent", item.get("percent", 0)))
        estimated_total = float(item.get("estimated_seconds") or 0)
        estimated_render = float(item.get("estimated_render_seconds") or max(30.0, estimated_total - 24.0))

        if reported >= 96:
            item["percent"] = max(int(item.get("percent", 0)), 96)
            item["busy"] = False
            gate_started = item.get("gate_started_at") or now
            gate_elapsed = max(0.0, now - float(gate_started))
            item["eta_seconds"] = max(5.0, 28.0 - gate_elapsed)
        else:
            # 心跳只刷新计时和 ETA。百分比必须来自 worker 的真实阶段/帧事件，
            # 避免启动较慢时按时间外推出 30%、50%，让用户误以为进度是假的。
            eta_seconds: float | None = None
            progress_fraction = (reported - 8) / 86.0
            last_progress_at = item.get("last_progress_at")
            has_recent_frame_progress = (
                12 < reported < 96
                and last_progress_at is not None
                and now - float(last_progress_at) <= 12.0
                and progress_fraction > 0.03
            )
            if has_recent_frame_progress:
                # 只有最近仍在更新的真实帧进度才用于速度外推；
                # 12% 是“渲染结束/进入门禁”的阶段事件，不能当成 12% 帧完成度。
                eta_seconds = max(
                    5.0,
                    elapsed / progress_fraction - elapsed + 22.0,
                )
            elif estimated_total > 0:
                eta_seconds = max(5.0, estimated_total - elapsed)
            item["eta_seconds"] = eta_seconds

        self.queue_changed.emit()

    def _on_succeeded(self, job_id: str, result: dict) -> None:
        item = self._find(job_id)
        if item:
            elapsed = None
            if item.get("started_at") is not None:
                elapsed = max(0.0, time.monotonic() - float(item["started_at"]))
                item["elapsed_seconds"] = elapsed
                sample_key = f"{item['effect'].get('id')}:{item['resolution']}"
                samples = self._duration_samples.setdefault(sample_key, [])
                samples.append(elapsed)
                del samples[:-5]
            item["status"] = "完成"
            item["percent"] = 100
            item["reported_percent"] = 100
            item["eta_seconds"] = 0.0
            item["stage"] = "已完成"
            item["result"] = result
            self.queue_changed.emit()
        self.task_succeeded.emit(job_id, result)

    def _on_failed(self, job_id: str, error: str) -> None:
        item = self._find(job_id)
        if item:
            item["status"] = "失败"
            item["stage"] = "失败，可查看原因"
            item["error"] = error
            self.queue_changed.emit()
        self.task_failed.emit(job_id, error)

    def _on_canceled(self, job_id: str) -> None:
        item = self._find(job_id)
        if item:
            item["status"] = "已取消"
            item["stage"] = "已取消，队列已暂停"
            item["error"] = ""
            self.queue_changed.emit()

    def _on_finished(self) -> None:
        self.current = None
        self._active_job_id = None
        if self.paused:
            self.queue_changed.emit()
        else:
            self._start_next()

    def pause_queue(self) -> None:
        self.paused = True
        if self.current:
            item = self._find(self._active_job_id or "")
            if item and item["status"] == "制作中":
                item["stage"] = "当前任务完成后暂停"
        self.queue_changed.emit()

    def resume_queue(self) -> None:
        self.paused = False
        self.queue_changed.emit()
        self._start_next()

    def toggle_pause(self) -> None:
        if self.paused:
            self.resume_queue()
        else:
            self.pause_queue()

    def remove_item(self, job_id: str) -> bool:
        item = self._find(job_id)
        if not item or item["status"] == "制作中":
            return False
        self.items.remove(item)
        self.queue_changed.emit()
        return True

    def remove_pending(self, job_id: str) -> None:
        # 兼容旧调用；UI 现在使用可处理等待/结束项的 remove_item。
        self.remove_item(job_id)

    def retry_job(self, job_id: str) -> bool:
        item = self._find(job_id)
        if not item or item["status"] != "失败":
            return False
        item.update({
            "status": "等待中",
            "percent": 0,
            "reported_percent": 0,
            "busy": False,
            "stage": "排队中",
            "started_at": None,
            "last_progress_at": None,
            "gate_started_at": None,
            "elapsed_seconds": 0.0,
            "eta_seconds": item.get("estimated_seconds"),
            "result": None,
            "error": "",
        })
        self.paused = False
        self.queue_changed.emit()
        self._start_next()
        return True

    def retry_failed(self) -> int:
        count = 0
        for item in list(self.items):
            if item.get("status") == "失败" and self.retry_job(item["job_id"]):
                count += 1
        return count

    def clear_finished(self) -> None:
        # 失败项保留，避免用户误清掉尚未查看原因的任务。
        self.items = [
            item for item in self.items
            if item["status"] in {"等待中", "制作中", "失败"}
        ]
        self.queue_changed.emit()

    def cancel_current(self) -> None:
        # 取消当前任务后暂停队列，避免用户还没确认就自动开始下一张。
        self.paused = True
        if self.current:
            item = self._find(self._active_job_id or "")
            if item and item["status"] == "制作中":
                item["stage"] = "正在取消…"
            self.current.cancel()
        self.queue_changed.emit()
