# -*- coding: utf-8 -*-
"""为“全文待补充”的论文上传 PDF，保留推荐记录、笔记与会话。"""
from __future__ import annotations

import base64
import re
import shutil
import sys
import time
from pathlib import Path

from . import reservoir
from .paths import DATA, PAPERS, ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from pdf_extract import extract_intro, first_pages_text  # noqa: E402


def attach_pdf(pid: str, date: str, data_url: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9._-]+", pid or ""):
        raise ValueError("invalid paper id")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date or ""):
        raise ValueError("invalid date")
    m = re.match(r"data:application/pdf;base64,(.+)", data_url or "", re.S)
    if not m:
        raise ValueError("仅支持 PDF 文件")
    try:
        data = base64.b64decode(m.group(1))
    except Exception:  # noqa: BLE001
        raise ValueError("PDF 数据损坏")
    if data[:5] != b"%PDF-":
        raise ValueError("文件不是 PDF")
    if len(data) > 80 * 1024 * 1024:
        raise ValueError("PDF 需小于 80MB")

    dest = PAPERS / date / f"{pid}.pdf"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        backup = PAPERS / date / f"{pid}.backup-{int(time.time())}.pdf"
        shutil.copy2(dest, backup)
    dest.write_bytes(data)

    intro = ""
    try:
        text = first_pages_text(str(dest), 5)
        intro = extract_intro(text)
    except Exception:  # noqa: BLE001
        intro = ""

    day_path = DATA / "days" / f"{date}.json"
    rows = reservoir.read(day_path, [])
    record = None
    for p in rows:
        if p.get("id") == pid:
            record = p
            break
    if record is None:
        raise ValueError("未找到该论文的推荐记录，请先推荐后再上传")
    record["pdf_local"] = f"papers/{date}/{pid}.pdf"
    record["has_pdf"] = True
    record["pdf_optional"] = False
    record["fulltext_status"] = "uploaded"
    if intro:
        record["intro"] = intro
        record["intro_kind"] = "pdf"
        record["intro_truncated"] = False
        record["intro_note"] = "全文由用户补充；引言从 PDF 自动抽取。"
    record["needs_translation"] = not bool(record.get("abstract_zh") and record.get("intro_zh"))
    reservoir.write(day_path, rows)

    pool = reservoir.read(reservoir.POOL, {"records": []})
    for p in pool.get("records", []):
        if p.get("id") == pid:
            p.update(pdf_local=record["pdf_local"], has_pdf=True, pdf_optional=False,
                     fulltext_status="uploaded")
            if intro:
                p["intro"] = intro
            break
    reservoir.write(reservoir.POOL, pool)

    index_path = DATA / "papers.json"
    index = reservoir.read(index_path, {"papers": []})
    for p in index.get("papers", []):
        if p.get("id") == pid and p.get("date") == date:
            p.update(record)
            break
    reservoir.write(index_path, index)
    return record
