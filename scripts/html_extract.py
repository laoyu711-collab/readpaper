# -*- coding: utf-8 -*-
"""优先从 arXiv HTML 版抽取 Introduction（文本干净，避免 PDF 双栏/字形伪影）。"""
from __future__ import annotations

import json
import os
import re

from bs4 import BeautifulSoup

from arxiv_client import BASE, ArxivClient

INTRO_CAP = 9000


def fetch_html(client: ArxivClient, arxiv_id: str) -> str | None:
    """抓取 arXiv HTML（experimental），失败返回 None。"""
    cache = os.path.join(client.cache_dir or "cache", f"html_{arxiv_id}.html")
    if os.path.exists(cache) and os.path.getsize(cache) > 5000:
        with open(cache, encoding="utf-8") as f:
            return f.read()
    try:
        raw = client._request(f"{BASE}/html/{arxiv_id}v1")  # noqa: SLF001
    except Exception:  # noqa: BLE001
        return None
    if b"<html" not in raw[:2000].lower():
        return None
    text = raw.decode("utf-8", "ignore")
    if client.cache_dir:
        os.makedirs(client.cache_dir, exist_ok=True)
        with open(cache, "w", encoding="utf-8") as f:
            f.write(text)
    return text


def _clean(text: str) -> str:
    text = text.replace("\u00ad", "")
    text = re.sub(r"[ \t]+", " ", text)
    # LaTeXML 在标签边界插空格，清理引用/括号周围的伪空格
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+\)", ")", text)
    text = re.sub(r"\s+([’'])\s*", r"\1", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _heading(sec) -> str:
    for tag in ("h1", "h2", "h3"):
        h = sec.select_one(tag)
        if h:
            return " ".join(h.get_text(" ", strip=True).split())
    return ""


def extract_intro_html(html: str) -> tuple[str, str, bool]:
    """返回 (intro_text, kind, truncated)。"""
    soup = BeautifulSoup(html, "lxml")
    root = soup.select_one("article") or soup
    sections = root.select("section")

    intro_sec = None
    for sec in sections:
        title = _heading(sec)
        if re.match(r"(?i)^(?:\d+\.?|[ivx]+\.?)?\s*introduction\b", title):
            intro_sec = sec
            break

    kind = "intro"
    if intro_sec is None:
        # 有些论文（如 Goodfire 风格）没有 "Introduction" 标题，取第一个有正文的 section
        for sec in sections:
            ps = sec.select("p")
            title = _heading(sec)
            if len(ps) >= 3 and not re.match(
                r"(?i)^(abstract|references|bibliography|appendix)", title
            ):
                intro_sec = sec
                kind = "first_section"
                break

    if intro_sec is None:
        return "", "none", False

    parts = []
    for p in intro_sec.select("p"):
        cls = " ".join(p.get("class") or [])
        if "ltx_bib" in cls or "ltx_note" in cls:
            continue
        t = " ".join(p.get_text(" ", strip=True).split())
        if t:
            parts.append(t)

    text = _clean("\n\n".join(parts))
    truncated = len(text) > INTRO_CAP
    return text[:INTRO_CAP], kind, truncated


def extract_affiliations_pdf(pdf_path: str) -> list[str]:
    """从 PDF 首页粗提单位，供 agent 归一化。"""
    from pdf_extract import guess_affiliations, page_text

    first = page_text(pdf_path, 0)
    # 去掉标题/作者后的邮箱行仍保留（单位常在首页）
    return guess_affiliations(first)
