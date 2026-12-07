# -*- coding: utf-8 -*-
"""开机自启入口：若 readpaper 未运行则静默启动，日志写入 logs/server.log。"""
from __future__ import annotations

import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "logs" / "server.log"
URL = "http://127.0.0.1:8765/api/config"


def running() -> bool:
    try:
        with urllib.request.urlopen(URL, timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def main() -> None:
    LOG.parent.mkdir(exist_ok=True)
    if running():
        return
    with open(LOG, "a", encoding="utf-8") as log:
        log.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] autostart readpaper\n")
        log.flush()
        flags = 0
        if sys.platform == "win32":
            flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
        subprocess.Popen(
            [sys.executable, str(ROOT / "server.py"), "--port", "8765"],
            cwd=str(ROOT),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=flags,
            close_fds=True,
        )


if __name__ == "__main__":
    main()
