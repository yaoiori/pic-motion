import sys

from .native_splash import show_splash


def main() -> int:
    # 无参数启动 GUI 时，在导入 PySide6 前先显示原生启动画面；
    # 带参数的命令行入口仍由对应模块处理，避免多余窗口闪现。
    splash = show_splash() if len(sys.argv) == 1 else None
    try:
        from .app import main as gui_main

        return gui_main(splash)
    except BaseException:
        if splash is not None:
            splash.close()
        raise


if __name__ == "__main__":
    sys.exit(main())
