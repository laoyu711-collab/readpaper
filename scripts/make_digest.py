# -*- coding: utf-8 -*-
"""生成每日推送的 Markdown 摘要（digest/<date>.md）。"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from readpaper.topics import topic_labels  # noqa: E402

DATA = ROOT / "data"
DIGEST = ROOT / "digest"

TOPIC_LABELS = topic_labels()

GUIDE_FIELDS = [
    ("motivation", "🎯 研究动机"),
    ("problem", "❓ 解决问题"),
    ("observation", "🔍 现象分析"),
    ("method", "🛠️ 主要方法"),
    ("experiments", "📊 数据与实验"),
    ("contributions", "⭐ 主要贡献"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=date.today().isoformat())
    args = ap.parse_args()

    papers = json.loads((DATA / "papers.json").read_text(encoding="utf-8"))["papers"]
    papers = [p for p in papers if p.get("date") == args.date]
    if not papers:
        print(f"no papers for {args.date}")
        return

    DIGEST.mkdir(exist_ok=True)
    topics = sorted({TOPIC_LABELS.get(t, t) for p in papers for t in p.get("topics", [])})
    lines = [
        f"# readpaper · LLM × Agent 安全论文日推 · {args.date}",
        "",
        f"> 今日 {len(papers)} 篇，覆盖：{'、'.join(topics)}。",
        f"> 本地 PDF：`papers/{args.date}/` ｜ 工作台：<http://127.0.0.1:8765> ｜ 总结：`summaries/`",
        "> 每篇沿用「结构化导读 + 中英原文」的组织方式：先给研究动机/方法/实验/贡献，再附完整摘要与引言翻译。",
        "",
        "---",
        "",
    ]
    for i, p in enumerate(papers, 1):
        pdf_line = (f"- **本地 PDF**：[{p.get('pdf_local')}](<{p.get('pdf_local')}>)"
                    if p.get("pdf_local") and p.get("has_pdf", True)
                    else "- **全文**：待补充（阅读页可上传 PDF）")
        lines += [
            f"## {i}. {p['title']}",
            "",
            f"**中文标题**：{p.get('title_zh') or '—'}",
            "",
            f"- **作者**：{', '.join(p.get('authors', []))}",
            f"- **单位**：{'；'.join(p.get('affiliations', [])) or '论文未标注'}",
            f"- **来源 / 日期**：{p.get('venue')} / {p.get('date')}",
            f"- **主题**：{'、'.join(TOPIC_LABELS.get(t, t) for t in p.get('topics', []))}",
            f"- **官方链接**：<{p.get('abs_url')}>",
            pdf_line,
            f"- **TL;DR**：{p.get('tldr') or '—'}",
            f"- **推荐理由**：{p.get('why') or '—'}",
            "",
        ]
        guide = p.get("guide") or {}
        if any(guide.get(k) for k, _ in GUIDE_FIELDS):
            lines += ["### 结构化导读", ""]
            for k, title in GUIDE_FIELDS:
                if guide.get(k):
                    lines += [f"**{title}**：{guide[k]}", ""]
        lines += [
            "### 摘要（英文）",
            "",
            p.get("abstract", "").strip() or "—",
            "",
            "### 摘要（中文）",
            "",
            p.get("abstract_zh", "").strip() or "（待翻译）",
            "",
            "### 引言（英文）",
            "",
            p.get("intro", "").strip() or "—",
            "",
            "### 引言（中文）",
            "",
            p.get("intro_zh", "").strip() or "（待翻译）",
            "",
        ]
        if p.get("intro_note"):
            lines += [f"> 注：{p['intro_note']}", ""]
        lines += ["---", ""]

    out = DIGEST / f"{args.date}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes, {len(papers)} papers)")


if __name__ == "__main__":
    main()
