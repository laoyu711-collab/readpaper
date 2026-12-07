# -*- coding: utf-8 -*-
"""构建顶会索引：python scripts/build_conferences.py [--venues usenix,iclr] [--merge]"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from readpaper import conferences  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--venues", default="", help="逗号分隔的 key；留空为全部")
    ap.add_argument("--years", default="2024,2025,2026")
    ap.add_argument("--merge", action="store_true", help="只重抓指定会议，保留其他会议")
    args = ap.parse_args()
    years = [int(x) for x in args.years.split(",") if x.strip()]
    venues = [x.strip() for x in args.venues.split(",") if x.strip()]
    if args.merge and venues:
        data = conferences.merge(venues, years)
    else:
        data = conferences.build(years, venues or None)
    print(f"index: {data['count']} records")
    for v in data["venues"]:
        print(f"  {v['label']}: {v['count']}")


if __name__ == "__main__":
    main()
