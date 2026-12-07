# -*- coding: utf-8 -*-
"""抓取候选论文 abs 元数据，辅助人工精选。"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from arxiv_client import ArxivClient  # noqa: E402

IDS = [
    "2611.08438", "2611.18514", "2611.07071", "2611.40293",
    "2611.29217", "2611.38450", "2611.34278",
    "2611.39468", "2611.08231", "2611.03280",
    "2611.19305", "2611.39688", "2611.35225",
    "2611.10843", "2611.11861", "2612.04649",
]


def main() -> None:
    c = ArxivClient(delay=2.0, cache_dir="cache")
    data = []
    for aid in IDS:
        try:
            rec = c.fetch_abs(aid)
        except Exception as exc:  # noqa: BLE001
            print(f"{aid} FAIL {exc}")
            continue
        data.append(rec)
        print(f"\n### {aid} | {rec['dateline']}")
        print("TITLE:", rec["title"])
        print("AUTHORS:", rec["authors_text"][:300])
        print("COMMENTS:", rec["comments"])
        print("SUBJECTS:", rec["subjects"])
        print("ABS:", rec["abstract"][:500])
    Path("cache/candidates.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
