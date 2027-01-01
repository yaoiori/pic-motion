# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import urllib.request

from PySide6.QtCore import QThread, Signal

from .catalog import RELEASES_URL, REPO_URL, VERSION


class UpdateChecker(QThread):
    checked = Signal(dict)
    failed = Signal(str)

    def run(self) -> None:
        url = "https://api.github.com/repos/yaoiori/pic-motion/releases/latest"
        request = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"WallpaperMotionStudio/{VERSION}",
        })
        try:
            with urllib.request.urlopen(request, timeout=12) as response:
                data = json.loads(response.read().decode("utf-8"))
            tag = str(data.get("tag_name") or "").lstrip("v")
            self.checked.emit({
                "current": VERSION,
                "latest": tag or VERSION,
                "name": data.get("name") or tag,
                "url": data.get("html_url") or RELEASES_URL,
                "body": data.get("body") or "",
                "repo": REPO_URL,
            })
        except Exception as exc:
            self.failed.emit(str(exc))
