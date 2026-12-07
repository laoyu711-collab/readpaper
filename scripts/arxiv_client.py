# -*- coding: utf-8 -*-
"""
arXiv 抓取客户端（仅依赖标准库 + bs4）。

用途：
  - 按关键词 + 提交日期范围检索 arXiv（advanced search 页面解析，稳定且不会触发 API 429）
  - 抓取 /abs/ 页面元数据（标题、作者、摘要、comments/venue、分类）
  - 下载 PDF

设计说明：
  arXiv 官方 Atom API 在共享 IP 下经常返回 429，因此这里走 HTML 检索页，
  这与浏览器访问行为一致，成功率更高。
"""
from __future__ import annotations

import gzip
import io
import json
import os
import random
import re
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

from bs4 import BeautifulSoup

BASE = "https://arxiv.org"
SEARCH = BASE + "/search/advanced"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36 PaperDigest/1.0"
)


class FetchError(RuntimeError):
    pass


class ArxivClient:
    def __init__(self, delay: float = 2.0, cache_dir: str | None = None, timeout: int = 60):
        self.delay = delay
        self.cache_dir = cache_dir
        self.timeout = timeout
        self._last = 0.0

    # ------------------------------------------------------------------ http
    def _request(self, url: str, retries: int = 3) -> bytes:
        wait = self.delay - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        headers = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate",
        }
        last_err: Exception | None = None
        for attempt in range(retries):
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    raw = resp.read()
                    if resp.headers.get("Content-Encoding") == "gzip":
                        raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
                    self._last = time.time()
                    return raw
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                time.sleep(4 + attempt * 5 + random.random() * 2)
        raise FetchError(f"GET failed: {url} :: {last_err}")

    # ---------------------------------------------------------------- search
    def search(
        self,
        term: str,
        from_date: date | None = None,
        to_date: date | None = None,
        size: int = 50,
        order: str = "-announced_date_first",
    ) -> list[dict]:
        """按关键词检索，返回结果列表（含摘要、comments、日期）。"""
        today = date.today()
        to_date = to_date or today
        from_date = from_date or (to_date - timedelta(days=21))
        params = {
            "advanced": "",
            "terms-0-operator": "AND",
            "terms-0-term": term,
            "terms-0-field": "all",
            "classification-include_cross_list": "include",
            "date-filter_by": "date_range",
            "date-from_date": from_date.isoformat(),
            "date-to_date": to_date.isoformat(),
            "date-date_type": "submitted_date",
            "abstracts": "show",
            # arXiv 高级检索只接受 25/50/100/200 这几档，其余取值会直接 400
            "size": "50" if size <= 50 else ("100" if size <= 100 else "200"),
            "order": order,
        }
        url = SEARCH + "?" + urllib.parse.urlencode(params)
        html = self._request(url).decode("utf-8", "ignore")
        return self.parse_search(html)

    @staticmethod
    def parse_search(html: str) -> list[dict]:
        soup = BeautifulSoup(html, "lxml")
        out = []
        for li in soup.select("li.arxiv-result"):
            title_el = li.select_one(".title")
            if not title_el:
                continue
            title = title_el.get_text(" ", strip=True)
            title = re.sub(r"^Title:\s*", "", title).strip()
            authors_el = li.select_one(".authors")
            authors = authors_el.get_text(" ", strip=True) if authors_el else ""
            authors = re.sub(r"^Authors:\s*", "", authors).strip()
            abs_el = li.select_one(".abstract-full")
            abstract = abs_el.get_text(" ", strip=True) if abs_el else ""
            abstract = re.sub(r"\s*△ Less\s*$", "", abstract).strip()
            meta_el = li.select_one(".is-size-7")
            meta = meta_el.get_text(" ", strip=True) if meta_el else ""
            link = ""
            for a in li.select("a"):
                href = a.get("href") or ""
                if "/abs/" in href:
                    link = href if href.startswith("http") else BASE + href
                    break
            arxiv_id = link.rsplit("/", 1)[-1] if link else ""
            if not arxiv_id:
                continue
            # meta 里可能包含 Submitted / Comments
            submitted = ""
            m = re.search(r"Submitted\s+(\d{1,2}\s+\w+,\s+\d{4})", meta)
            if m:
                try:
                    submitted = datetime.strptime(m.group(1), "%d %B, %Y").date().isoformat()
                except ValueError:
                    submitted = ""
            comments = ""
            c = re.search(r"Comments:\s*(.*)", meta)
            if c:
                comments = c.group(1).strip()
            cats = ""
            cm = re.search(r"(?:Subjects|Primary Subject):\s*([^;]+)", meta)
            if cm:
                cats = cm.group(1).strip()
            out.append(
                {
                    "arxiv_id": arxiv_id,
                    "title": title,
                    "authors_text": authors,
                    "authors": [a.strip() for a in authors.split(",") if a.strip()],
                    "abstract": abstract,
                    "comments": comments,
                    "submitted": submitted,
                    "categories": cats,
                    "abs_url": f"{BASE}/abs/{arxiv_id}",
                    "pdf_url": f"{BASE}/pdf/{arxiv_id}",
                    "source": "arXiv",
                }
            )
        return out

    # ------------------------------------------------------------------- abs
    def fetch_abs(self, arxiv_id: str) -> dict:
        cache_file = None
        if self.cache_dir:
            safe = re.sub(r"[^0-9A-Za-z._-]", "_", arxiv_id)
            cache_file = os.path.join(self.cache_dir, f"abs_{safe}.json")
            if os.path.exists(cache_file):
                with open(cache_file, encoding="utf-8") as f:
                    return json.load(f)
        html = self._request(f"{BASE}/abs/{arxiv_id}").decode("utf-8", "ignore")
        soup = BeautifulSoup(html, "lxml")
        title_el = soup.select_one("h1.title")
        title = title_el.get_text(" ", strip=True) if title_el else ""
        title = re.sub(r"^Title:\s*", "", title).strip()
        authors_el = soup.select_one("div.authors")
        authors_text = authors_el.get_text(" ", strip=True) if authors_el else ""
        authors_text = re.sub(r"^Authors:\s*", "", authors_text).strip()
        abstract_el = soup.select_one("blockquote.abstract") or soup.select_one("div.abstract")
        abstract = abstract_el.get_text(" ", strip=True) if abstract_el else ""
        abstract = re.sub(r"^Abstract:\s*", "", abstract).strip()
        comments_el = soup.select_one("td.comments")
        comments = comments_el.get_text(" ", strip=True) if comments_el else ""
        subjects_el = soup.select_one("td.subjects")
        subjects = subjects_el.get_text(" ", strip=True) if subjects_el else ""
        dateline_el = soup.select_one("div.dateline") or soup.select_one("td.dateline")
        dateline = dateline_el.get_text(" ", strip=True) if dateline_el else ""
        journal_el = soup.select_one("td.journal-ref")
        journal = journal_el.get_text(" ", strip=True) if journal_el else ""
        doi = ""
        dm = re.search(r"DOI:\s*10\.\S+", soup.get_text(" ", strip=True))
        if dm:
            doi = dm.group(0)[5:].strip()
        rec = {
            "arxiv_id": arxiv_id,
            "title": title,
            "authors_text": authors_text,
            "authors": [a.strip() for a in authors_text.split(",") if a.strip()],
            "abstract": abstract,
            "comments": comments,
            "subjects": subjects,
            "dateline": dateline,
            "journal_ref": journal,
            "doi": doi,
            "abs_url": f"{BASE}/abs/{arxiv_id}",
            "pdf_url": f"{BASE}/pdf/{arxiv_id}",
            "source": "arXiv",
        }
        if cache_file:
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(rec, f, ensure_ascii=False, indent=2)
        return rec

    # ------------------------------------------------------------------- pdf
    def download_pdf(self, arxiv_id: str, dest: str, force: bool = False) -> str:
        if os.path.exists(dest) and os.path.getsize(dest) > 100_000 and not force:
            with open(dest, "rb") as f:
                if f.read(5) == b"%PDF-":
                    return dest
        data = self._request(f"{BASE}/pdf/{arxiv_id}")
        if data[:5] != b"%PDF-":
            raise FetchError(f"下载的不是 PDF：{arxiv_id}（可能被反爬/重定向）")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(data)
        return dest
