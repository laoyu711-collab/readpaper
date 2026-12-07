# -*- coding: utf-8 -*-
"""数据快照：python scripts/backup.py --tag pre-update [--with-pdfs]"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from readpaper.backup import main  # noqa: E402

if __name__ == "__main__":
    main()
