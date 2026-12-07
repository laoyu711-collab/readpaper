# -*- coding: utf-8 -*-
"""命令行入口：python -m readpaper  （或 python server.py）。"""
from __future__ import annotations

import argparse

from .httpd import run


def main() -> None:
    ap = argparse.ArgumentParser(prog="readpaper")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args()
    run(args.host, args.port)


if __name__ == "__main__":
    main()
