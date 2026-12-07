# -*- coding: utf-8 -*-
"""探索：按方向检索近一个月 arXiv 论文，输出候选清单。"""
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from arxiv_client import ArxivClient  # noqa: E402

QUERIES = {
    "interpretability": "mechanistic interpretability language model",
    "representation": "representation engineering activation steering",
    "jailbreak": "jailbreak safety alignment large language model",
    "hallucination": "hallucination large language model detection",
    "aigc_detection": "AI-generated text detection",
    "watermark": "watermark large language model",
    "agent_security": "agent security prompt injection tool-using",
}


def main() -> None:
    c = ArxivClient(delay=2.0, cache_dir="cache")
    end = date(2026, 12, 4)
    start = date(2026, 10, 25)
    all_rows = []
    for key, q in QUERIES.items():
        print(f"== {key}: {q}", flush=True)
        try:
            rows = c.search(q, from_date=start, to_date=end, size=40)
        except Exception as exc:  # noqa: BLE001
            print("  FAIL", exc)
            continue
        for r in rows:
            all_rows.append({"topic": key, **r})
        print(f"  got {len(rows)}")
    Path("cache").mkdir(exist_ok=True)
    Path("cache/explore.json").write_text(
        json.dumps(all_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    # 按方向打印标题 + 日期 + comments
    for key in QUERIES:
        print(f"\n### {key}")
        for r in all_rows:
            if r["topic"] != key:
                continue
            print(f"{r['submitted']} {r['arxiv_id']} | {r['title'][:110]} | {r['comments'][:90]}")


if __name__ == "__main__":
    main()
