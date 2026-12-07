# -*- coding: utf-8 -*-
"""手动 / 定时推送入口：python scripts/push_once.py --date YYYY-MM-DD"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from readpaper.push import main  # noqa: E402

if __name__ == "__main__":
    main()
