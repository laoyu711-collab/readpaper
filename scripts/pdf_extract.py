# -*- coding: utf-8 -*-
"""PDF 文本抽取：首页（作者/单位）、Introduction 段落。"""
from __future__ import annotations

import re

import fitz  # PyMuPDF


def page_text(pdf_path: str, page_no: int = 0) -> str:
    with fitz.open(pdf_path) as doc:
        if page_no >= len(doc):
            return ""
        return doc[page_no].get_text("text")


def first_pages_text(pdf_path: str, pages: int = 3) -> str:
    with fitz.open(pdf_path) as doc:
        return "\n".join(doc[i].get_text("text") for i in range(min(pages, len(doc))))


def full_text(pdf_path: str, max_pages: int = 40) -> str:
    with fitz.open(pdf_path) as doc:
        return "\n".join(doc[i].get_text("text") for i in range(min(max_pages, len(doc))))


SECTION_STOP = re.compile(
    r"(?im)^\s*(?:\d+\.?\d*|[IVX]+)\s*[\.\)]?\s*"
    r"(?:Related\s+Work|Background|Preliminaries?|Preliminary|Motivation|"
    r"Problem\s+(?:Setup|Formulation|Statement)|Method(?:ology)?|Approach|"
    r"Threat\s+Model|Experimental?\s+Setup|Evaluation)\b"
)


def extract_intro(text: str, max_chars: int = 14000) -> str:
    """从全文定位 Introduction，截到下一个章节标题。找不到返回空串。"""
    m = re.search(r"(?im)^\s*(?:\d+\.?\d*|[IVX]+)\s*[\.\)]?\s*Introduction\s*$", text)
    if not m:
        m = re.search(r"(?im)^\s*Introduction\s*$", text)
    if not m:
        return ""
    start = m.end()
    stop = SECTION_STOP.search(text, start + 50)
    body = text[start : stop.start() if stop else start + max_chars]
    # 清理页眉页脚、多余空白
    body = re.sub(r"(?m)^\s*[—\-–]\s*\d+\s*[—\-–]\s*$", "", body)
    body = re.sub(r"(?m)^\s*\d{1,3}\s*$", "", body)
    body = re.sub(r"[ \t]+", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return body[:max_chars]


AFFIL_HINT = re.compile(
    r"(?i)(universit|institut|college|school of|laborator|lab\b|research|"
    r"academy|centre|center|foundation|inc\b|corp\b|ltd\b|gmbh|"
    r"google|deepmind|microsoft|meta\s|openai|anthropic|nvidia|ibm|amazon|"
    r"apple|bytedance|alibaba|tencent|baidu|huawei|tsinghua|peking|"
    r"shanghai|zhejiang|stanford|berkeley|mit\b|harvard|oxford|cambridge|"
    r"eth\s|epfl|max\s+planck|@)"
)


def guess_affiliations(first_page: str) -> list[str]:
    """从首页标题/作者区里粗提单位行（供人工/LLM 复核）。"""
    lines = [ln.strip() for ln in first_page.splitlines() if ln.strip()]
    # 作者区一般在 Abstract 之前
    cut = len(lines)
    for i, ln in enumerate(lines):
        if re.match(r"(?i)^abstract\b", ln) or re.match(r"(?i)^a\s*b\s*s\s*t\s*r\s*a\s*c\s*t", ln):
            cut = i
            break
    cand = []
    for ln in lines[:cut]:
        if len(ln) > 160 or len(ln) < 4:
            continue
        # 过滤明显的标题行（过长、无单位关键词）
        if AFFIL_HINT.search(ln) and not re.match(r"(?i)^(doi|arxiv|preprint)", ln):
            cand.append(re.sub(r"\s+", " ", ln))
    # 去掉纯 URL / 邮箱
    cand = [c for c in cand if not re.match(r"^(https?://|www\.)", c)]
    seen, out = set(), []
    for c in cand:
        k = c.lower()
        if k not in seen:
            seen.add(k)
            out.append(c)
    return out[:8]
