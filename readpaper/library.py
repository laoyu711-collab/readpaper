# -*- coding: utf-8 -*-
"""论文库读取与总结存取。"""
from __future__ import annotations

import json
import re

from .paths import PAPERS_INDEX, SUMMARIES

def load_papers() -> dict:
    data = {"generated_at": "", "count": 0, "papers": []}
    if PAPERS_INDEX.exists():
        try:
            data = json.loads(PAPERS_INDEX.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    summary_sizes = {}
    if SUMMARIES.exists():
        for f in SUMMARIES.glob("*.md"):
            text = f.read_text(encoding="utf-8").strip()
            summary_sizes[f.stem] = len(text)
    for p in data.get("papers", []):
        p["has_summary"] = summary_sizes.get(p["id"], 0) > 0
        p["summary_chars"] = summary_sizes.get(p["id"], 0)
        rel = p.get("pdf_local") or ""
        p["has_pdf"] = bool(rel) and (PAPERS_INDEX.parent.parent / rel).resolve().is_file()
    return data


def valid_id(pid: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9._-]+", pid or ""))


def get_summary(pid: str) -> str:
    f = SUMMARIES / f"{pid}.md"
    return f.read_text(encoding="utf-8") if f.exists() else ""


def save_summary(pid: str, content: str) -> int:
    SUMMARIES.mkdir(exist_ok=True)
    (SUMMARIES / f"{pid}.md").write_text(content, encoding="utf-8")
    return len(content.strip())
