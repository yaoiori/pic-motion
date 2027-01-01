# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve()

# v066 已下线 block-strengthened-a；源文件保留在工程/归档中供历史追溯，
# 但 v0.5.0 分发包不携带该效果的预览、海报、引擎和一次性修复脚本。
EXCLUDED_TREE_FILES = {
    "assets/preview-proxy/block-strengthened-a.mp4",
    "assets/posters/block-strengthened-a.jpg",
    "legacy_scripts/render_block_assemble_strengthened.py",
    "legacy_scripts/repair_strengthened_tail.py",
}


def collect_tree(src: Path, dest: str) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for path in sorted(src.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(src).as_posix()
        package_key = f"{Path(dest).as_posix().rstrip('/')}/{relative}"
        if package_key in EXCLUDED_TREE_FILES:
            continue
        target_dir = (Path(dest) / path.parent.relative_to(src)).as_posix() if path.parent != src else Path(dest).as_posix()
        items.append((str(path), target_dir))
    return items


datas = []
datas += collect_tree(ROOT / "assets" / "preview-proxy", "assets/preview-proxy")
datas += collect_tree(ROOT / "assets" / "posters", "assets/posters")
datas += collect_tree(ROOT / "legacy_scripts", "legacy_scripts")
datas += collect_tree(ROOT / "scripts", "scripts")
datas += collect_tree(ROOT / "bin", "bin")
datas += [
    (str(ROOT / "assets" / "app-icon.png"), "assets"),
    (str(ROOT / "assets" / "app-icon.ico"), "assets"),
    (str(ROOT / "assets" / "splash.bmp"), "assets"),
]
datas += collect_tree(ROOT / "assets" / "fonts", "assets/fonts")
datas += [
    (str(ROOT / "README.md"), "."),
    (str(ROOT / "RELEASE_NOTES.md"), "."),
    (str(ROOT / "使用说明.txt"), "."),
    (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
]
binaries = []
hiddenimports = [
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtNetwork",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "cv2",
    "numpy",
    "PIL",
]

for package in ("cv2", "PIL"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuick3D",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="WallpaperMotionStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "assets" / "app-icon.ico"),
    version=str(ROOT / "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="WallpaperMotionStudio",
)
