# -*- coding: utf-8 -*-
"""顶会元数据导入（无全文推荐）。"""
from __future__ import annotations

import hashlib
import json

from . import reservoir
from .paths import DATA
from .topics import load_topics


def _ident(title: str, venue: str, year: str) -> str:
    h = hashlib.sha1(f"{title}|{venue}|{year}".encode("utf-8")).hexdigest()[:12]
    return f"conf-{h}"


def import_metadata(payload: dict) -> dict:
    title = str(payload.get("title", "")).strip()
    abstract = str(payload.get("abstract", "")).strip()
    venue = str(payload.get("venue", "")).strip()
    year = str(payload.get("year", "")).strip()
    if not title or not abstract or not venue:
        raise ValueError("标题、摘要、会议不能为空")
    if len(abstract) < 80:
        raise ValueError("摘要过短，无法判断主题相关性")
    enabled = {d["key"] for d in load_topics()["directions"] if d.get("enabled", True)}
    topics = [t for t in (payload.get("topics") or []) if t in enabled]
    if not topics:
        raise ValueError("至少选择一个推送类型")
    authors = [x.strip() for x in str(payload.get("authors", "")).replace(";", ",").split(",") if x.strip()]
    affs = [x.strip() for x in str(payload.get("affiliations", "")).replace(";", ",").split(",") if x.strip()]
    url = str(payload.get("url", "")).strip()
    pid = _ident(title, venue, year)
    record = {
        "id": pid,
        "arxiv_id": "",
        "title": title,
        "title_zh": "",
        "authors": authors[:50],
        "affiliations": affs[:20],
        "venue": venue,
        "venue_claim": "用户导入的顶会元数据；未核验官方录用状态",
        "venue_status": "user_imported",
        "published": year,
        "submitted": "",
        "topics": topics,
        "abs_url": url,
        "pdf_url": url,
        "pdf_local": "",
        "pdf_optional": True,
        "has_pdf": False,
        "abstract": abstract,
        "abstract_zh": "",
        "intro": "",
        "intro_zh": "",
        "intro_note": "该论文暂无全文，仅有标题/摘要/会议元数据；请补充 PDF 后生成引言与全文导读。",
        "why": "顶会元数据导入：标题与摘要匹配研究方向；暂无全文，需补充 PDF。",
        "tldr": "",
        "guide": {},
        "source": "conference_import",
        "verification_status": "metadata_only",
        "evidence_level": "title_abstract_conference",
        "recommendation_basis": "标题、摘要、会议、关注机构（如有）；非全文核验",
        "score": 50,
    }
    pool = reservoir.read(reservoir.POOL, {"records": []})
    records = pool.setdefault("records", [])
    for i, old in enumerate(records):
        if old.get("id") == pid:
            record.update({k: old[k] for k in ("score", "topics") if k in old})
            records[i] = record
            break
    else:
        records.append(record)
    reservoir.write(reservoir.POOL, pool)
    reservoir.write(DATA / "conference_imports.json", {
        "updated_at": reservoir.now().isoformat(),
        "records": [r for r in records if r.get("source") == "conference_import"],
    })
    return record
