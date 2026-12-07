# -*- coding: utf-8 -*-
"""顶会索引：用 OpenAlex 统一抓取 2024–2026 顶会论文元数据，按方向轨道归类。"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time

import requests
from bs4 import BeautifulSoup

from .paths import DATA, ROOT

INDEX = DATA / "conferences.json"
TRANS = DATA / "conference_translations.json"
ECCV_CACHE = DATA / "eccv.json"
BUILD_STATE = DATA / "conference_build.json"
BUILD_LOCK = DATA / "conference_build.lock"
_build_thread = None
YEARS = [2024, 2025, 2026]
OPENALEX = "https://api.openalex.org/works"
MAILTO = os.environ.get("OPENALEX_MAILTO", "readpaper@example.com")
TOPIC_SEARCH = (
    "jailbreak OR prompt injection OR agent security OR LLM agent OR tool use OR multi-agent OR "
    "alignment OR safety OR interpretability OR mechanistic interpretability OR sparse autoencoder OR "
    "activation steering OR representation engineering OR hallucination OR factuality OR watermark OR "
    "AI-generated detection OR backdoor OR poisoning OR membership inference OR privacy leakage OR "
    "guardrail OR red teaming OR unlearning"
)
ECVA_LIST = "https://www.ecva.net/papers.php"
ECVA_BASE = "https://www.ecva.net/"

VENUES = [
    {"key": "sp", "label": "IEEE S&P", "source": "S4210233669", "kind": "security"},
    {"key": "usenix", "label": "USENIX Security", "source": "S4306421123", "kind": "security"},
    {"key": "ccs", "label": "ACM CCS", "source": "S4393917527", "kind": "security"},
    {"key": "ndss", "label": "NDSS", "source": "S4306420590", "kind": "security"},
    {"key": "icml", "label": "ICML", "source": "S4306419644", "kind": "ai"},
    {"key": "iclr", "label": "ICLR", "source": "S4306419637", "kind": "ai"},
    {"key": "neurips", "label": "NeurIPS", "source": "S4363606243", "kind": "ai"},
    {"key": "acl", "label": "ACL", "source": "S4393915740", "kind": "nlp"},
    {"key": "emnlp", "label": "EMNLP", "source": "S4363608991", "kind": "nlp"},
    {"key": "naacl", "label": "NAACL", "source": "S4363608774", "kind": "nlp"},
    {"key": "aaai", "label": "AAAI", "source": "S4210191458", "kind": "ai"},
    {"key": "ijcai", "label": "IJCAI", "source": "S4306419999", "kind": "ai"},
    {"key": "cvpr", "label": "CVPR", "source": "S4210176548", "kind": "vision"},
    {"key": "iccv", "label": "ICCV", "source": "S4363607764", "kind": "vision"},
    # OpenAlex 对 ECCV 的覆盖较弱；保留入口，不足时页面会如实显示数量。
    {"key": "eccv", "label": "ECCV", "source": "S4306418318", "kind": "vision"},
]

TRACKS = [
    ("agent_security", "Agent 安全", re.compile(
        r"(?i)\b(agent(ic|s)?|multi[- ]?agent|tool[- ]?(use|call|using)|prompt injection|"
        r"indirect injection|computer[- ]use|mcp|memory poison|tool poison|browser agent)\b")),
    ("llm_safety", "LLM 安全 / 越狱", re.compile(
        r"(?i)(jailbreak|safety alignment|alignment|red[- ]?team|harmful|refusal|backdoor|"
        r"poison|data poisoning|membership inference|privacy leakage|guardrail|adversarial prompt|"
        r"llm safety|safety of (large )?language)")),
    ("interpretability", "可解释性与表征", re.compile(
        r"(?i)(mecha(nistic)? interpretab|interpretab|sparse autoencoder|\bsae\b|circuit|"
        r"prob(e|ing)|activation steering|representation engineering|steering vector|"
        r"concept (vector|subspace)|attribution|logit lens|transcoder)")),
    ("hallucination", "幻觉与可信", re.compile(
        r"(?i)(hallucin|factual|faithful|grounded|uncertainty|calibrat|retrieval[- ]augmented|"
        r"rag\b|truthful|trustworth)")),
    ("detection_watermark", "AIGC 检测与水印", re.compile(
        r"(?i)(watermark|ai[- ]generated|generated (text|image|media)|deepfake|"
        r"synthetic (text|media|image)|provenance|detector|machine[- ]generated)")),
]

SKIP_TITLE = re.compile(r"(?i)^(front matter|preface|introduction to|table of contents|editorial|index)")


def _abstract(inv) -> str:
    if not isinstance(inv, dict) or not inv:
        return ""
    words = []
    for word, positions in inv.items():
        for pos in positions:
            words.append((pos, word))
    words.sort()
    return " ".join(w for _, w in words)


def _authorships(items) -> tuple[list[str], list[str]]:
    authors, affs = [], []
    for a in items or []:
        name = (a.get("author") or {}).get("display_name")
        if name:
            authors.append(name)
        for inst in a.get("institutions") or []:
            n = inst.get("display_name")
            if n and n not in affs:
                affs.append(n)
        for raw in a.get("raw_affiliation_strings") or []:
            n = str(raw).strip()
            if n and n not in affs and len(n) < 160:
                affs.append(n)
    return authors, affs


def _track(title: str, abstract: str):
    text = f"{title} {abstract}"
    tags = [key for key, _, rx in TRACKS if rx.search(text)]
    if not tags:
        return None, []
    primary = tags[0]
    return primary, tags


def _fetch_venue(venue: dict, years: list[int], pages: int = 60) -> list[dict]:
    results = []
    params = {
        "filter": f"primary_location.source.id:{venue['source']},publication_year:{'|'.join(map(str, years))}",
        "search": TOPIC_SEARCH,
        "per-page": 200,
        "mailto": MAILTO,
        "select": "id,title,abstract_inverted_index,authorships,primary_location,publication_year,doi,cited_by_count,type",
    }
    key = os.environ.get("OPENALEX_API_KEY", "")
    if key:
        params["api_key"] = key
    for page in range(1, pages + 1):
        params["page"] = page
        data = None
        for attempt in range(5):
            try:
                r = requests.get(OPENALEX, params=params, timeout=60)
                if r.status_code == 200:
                    data = r.json()
                    break
                if r.status_code == 429:
                    time.sleep(8 + attempt * 4)
                else:
                    time.sleep(2 + attempt * 2)
            except Exception:
                time.sleep(2 + attempt * 2)
        if data is None:
            raise RuntimeError(f"OpenAlex request failed for {venue['label']} page {page}")
        rows = data.get("results", [])
        if not rows:
            break
        for w in rows:
            title = (w.get("title") or "").strip()
            abstract = _abstract(w.get("abstract_inverted_index")).strip()
            if not title or SKIP_TITLE.search(title) or len(abstract) < 80:
                continue
            primary, tags = _track(title, abstract)
            if not primary:
                continue
            authors, affs = _authorships(w.get("authorships"))
            loc = w.get("primary_location") or {}
            url = loc.get("landing_page_url") or ""
            doi = w.get("doi") or ""
            if not url and doi:
                url = doi
            results.append({
                "id": (w.get("id") or "").rsplit("/", 1)[-1],
                "conference": venue["key"],
                "conference_label": venue["label"],
                "year": w.get("publication_year"),
                "track": primary,
                "tracks": tags,
                "title": title,
                "abstract": abstract,
                "abstract_zh": "",
                "authors": authors[:30],
                "affiliations": affs[:20],
                "url": url,
                "doi": doi,
                "cited_by_count": w.get("cited_by_count", 0),
            })
        if page >= (data.get("meta", {}).get("count", 0) + 199) // 200:
            break
        time.sleep(0.3)
    return results


def _ecva_affiliations(pdf_url: str) -> list[str]:
    try:
        import fitz
        r = requests.get(pdf_url, timeout=60)
        if r.status_code != 200:
            return []
        doc = fitz.open(stream=r.content, filetype="pdf")
        text = doc[0].get_text() if len(doc) else ""
        doc.close()
    except Exception:
        return []
    out = []
    for line in text.splitlines()[:40]:
        line = line.strip()
        if 4 < len(line) < 120 and re.search(r"(?i)(university|institute|laborator|college|school|academy|research|google|microsoft|meta|nvidia|amazon|apple|tencent|alibaba|bytedance)", line):
            if line not in out:
                out.append(line)
    return out[:8]


def _fetch_ecva(year: int = 2024) -> list[dict]:
    """ECCV 不在 OpenAlex 会议源中，单独抓 ECVA 官方论文页。"""
    if year != 2024:
        return []
    try:
        r = requests.get(ECVA_LIST, timeout=90)
        if r.status_code != 200:
            return []
    except Exception:
        return []
    head = f"ECCV {year} Papers"
    nxt = f"ECCV {year - 2} Papers"
    text = r.text
    if head not in text:
        return []
    seg = text.split(head, 1)[1].split(nxt, 1)[0]
    soup = BeautifulSoup(seg, "html.parser")
    records = []
    for dt in soup.find_all("dt"):
        title = dt.get_text(" ", strip=True)
        if not title or SKIP_TITLE.search(title):
            continue
        primary, _ = _track(title, "")
        if not primary:
            continue
        link = dt.find("a")
        if not link:
            continue
        page_url = link.get("href", "")
        page_url = page_url if page_url.startswith("http") else ECVA_BASE + page_url.lstrip("/")
        dd = dt.find_next_sibling("dd")
        authors = [x.strip().rstrip("*") for x in dd.get_text(" ", strip=True).split(",") if x.strip()] if dd else []
        links = dd.find_next_sibling("dd") if dd else None
        pdf_url = doi = ""
        if links:
            for a in links.find_all("a"):
                href = a.get("href", "")
                if href.lower().endswith(".pdf") and "supp" not in href:
                    pdf_url = href if href.startswith("http") else ECVA_BASE + href.lstrip("/")
                if "doi.org" in href:
                    doi = href
        try:
            pr = requests.get(page_url, timeout=60)
            psoup = BeautifulSoup(pr.text, "html.parser")
            box = psoup.find(id="abstract")
            abstract = box.get_text(" ", strip=True) if box else ""
            if abstract.startswith('"') and abstract.endswith('"'):
                abstract = abstract[1:-1]
        except Exception:
            abstract = ""
        if len(abstract) < 80:
            continue
        primary, tags = _track(title, abstract)
        if not primary:
            continue
        records.append({
            "id": f"ecva-{year}-{len(records) + 1}",
            "conference": "eccv",
            "conference_label": "ECCV",
            "year": year,
            "track": primary,
            "tracks": tags,
            "title": title,
            "abstract": abstract,
            "abstract_zh": "",
            "authors": authors[:30],
            "affiliations": _ecva_affiliations(pdf_url) if pdf_url else [],
            "url": page_url,
            "doi": doi,
            "pdf_url": pdf_url,
            "cited_by_count": 0,
        })
        time.sleep(0.15)
    return records


def _state(obj=None):
    if obj is None:
        if not BUILD_STATE.exists():
            return {}
        try:
            return json.loads(BUILD_STATE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    BUILD_STATE.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    return obj


def empty() -> dict:
    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "years": YEARS,
        "venues": [{"key": v["key"], "label": v["label"], "kind": v["kind"], "count": 0, "source": "未抓取"} for v in VENUES],
        "tracks": [{"key": k, "label": label} for k, label, _ in TRACKS],
        "count": 0,
        "records": [],
    }
    INDEX.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def build_status() -> dict:
    st = _state()
    if st.get("status") == "running":
        alive = _build_thread is not None and _build_thread.is_alive()
        if not alive:
            st.update(status="interrupted", error="抓取进程已中断；可重新点击抓取。", finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
            _state(st)
    return st


def start_build() -> dict:
    global _build_thread
    with threading.Lock():
        st = build_status()
        if st.get("status") == "running":
            return {"started": False, "status": st}
        if INDEX.exists():
            import shutil
            from .paths import ROOT as project_root
            backup = project_root / "backups" / f"conferences-before-build-{time.strftime('%Y%m%d-%H%M%S')}.json"
            backup.parent.mkdir(exist_ok=True)
            shutil.copy2(INDEX, backup)
        try:
            BUILD_LOCK.write_text(str(os.getpid()), encoding="utf-8")
        except OSError:
            pass
        st = {"status": "running", "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "pid": os.getpid(),
              "years": YEARS, "venues": len(VENUES)}
        _state(st)
        _build_thread = threading.Thread(target=_build_worker, daemon=True)
        _build_thread.start()
        return {"started": True, "status": st}


def _build_worker() -> None:
    try:
        data = build()
        _state({"status": "done", "count": data.get("count", 0), "venues": data.get("venues", []),
                "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    except Exception as exc:  # noqa: BLE001
        _state({"status": "failed", "error": str(exc)[:800], "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    finally:
        try:
            BUILD_LOCK.unlink()
        except OSError:
            pass


def _load():
    if not INDEX.exists():
        return {"records": [], "venues": [], "tracks": [{"key": k, "label": v} for k, v, _ in TRACKS], "years": YEARS}
    return json.loads(INDEX.read_text(encoding="utf-8"))


def _translations() -> dict:
    if not TRANS.exists():
        return {}
    try:
        return json.loads(TRANS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def meta() -> dict:
    data = _load()
    counts = {}
    track_counts = {}
    for r in data.get("records", []):
        key = (r["conference"], r["year"])
        counts[key] = counts.get(key, 0) + 1
        tc = track_counts.setdefault(key, {})
        for t in (r.get("tracks") or [r.get("track")]):
            tc[t] = tc.get(t, 0) + 1
    out = []
    for v in VENUES:
        years = {}
        tracks = {}
        for y in YEARS:
            years[str(y)] = counts.get((v["key"], y), 0)
            tracks[str(y)] = track_counts.get((v["key"], y), {})
        out.append({"key": v["key"], "label": v["label"], "kind": v["kind"],
                    "years": years, "track_counts": tracks})
    return {"generated_at": data.get("generated_at"), "count": len(data.get("records", [])),
            "years": data.get("years", YEARS), "venues": out,
            "tracks": data.get("tracks") or [{"key": k, "label": v} for k, v, _ in TRACKS]}


def query(conference: str = "", year: str = "", track: str = "", q: str = "", offset: int = 0, limit: int = 60) -> dict:
    data = _load()
    tr = _translations()
    rows = data.get("records", [])
    if conference:
        rows = [r for r in rows if r.get("conference") == conference]
    if year:
        rows = [r for r in rows if str(r.get("year")) == str(year)]
    if track:
        rows = [r for r in rows if track in (r.get("tracks") or [r.get("track")])]
    if q:
        low = q.lower()
        rows = [r for r in rows if low in (r.get("title", "") + " " + r.get("abstract", "") + " " + " ".join(r.get("authors", []))).lower()]
    rows = sorted(rows, key=lambda r: (str(r.get("year", "")), r.get("cited_by_count", 0)), reverse=True)
    total = len(rows)
    page = rows[offset:offset + min(max(limit, 1), 100)]
    for r in page:
        r["abstract_zh"] = tr.get(r["id"], "")
    return {"total": total, "offset": offset, "limit": limit, "records": page}


def translate(pid: str) -> str:
    from . import llm
    data = _load()
    rec = next((r for r in data.get("records", []) if r.get("id") == pid), None)
    if not rec:
        raise ValueError("未找到该会议论文")
    tr = _translations()
    if tr.get(pid):
        return tr[pid]
    text = llm.translate(rec.get("abstract", ""))
    tr[pid] = text
    TRANS.write_text(json.dumps(tr, ensure_ascii=False, indent=2), encoding="utf-8")
    return text


TRACK_TOPIC = {
    "agent_security": "agent_security",
    "llm_safety": "jailbreak",
    "interpretability": "interpretability",
    "hallucination": "hallucination",
    "detection_watermark": "aigc_detection",
}


def import_to_pool(pid: str) -> dict:
    from . import conference
    data = _load()
    rec = next((r for r in data.get("records", []) if r.get("id") == pid), None)
    if not rec:
        raise ValueError("未找到该会议论文")
    topics = [TRACK_TOPIC[t] for t in (rec.get("tracks") or [rec.get("track")]) if t in TRACK_TOPIC]
    if not topics:
        topics = ["jailbreak"]
    payload = {
        "title": rec.get("title"),
        "abstract": rec.get("abstract"),
        "authors": ", ".join(rec.get("authors", [])),
        "affiliations": ", ".join(rec.get("affiliations", [])),
        "venue": f"{rec.get('conference_label')} {rec.get('year')}",
        "year": str(rec.get("year", "")),
        "url": rec.get("url", ""),
        "topics": topics,
    }
    record = conference.import_metadata(payload)
    record["conference_index_id"] = pid
    return record


def build(years: list[int] | None = None, venues: list[str] | None = None) -> dict:
    years = years or YEARS
    selected = [v for v in VENUES if not venues or v["key"] in venues]
    records = []
    stats = []
    for v in selected:
        print(f"[conferences] {v['label']} ...", flush=True)
        if v["key"] == "eccv":
            if ECCV_CACHE.exists() and 2024 in years:
                rows = json.loads(ECCV_CACHE.read_text(encoding="utf-8"))
            else:
                rows = _fetch_ecva(2024) if 2024 in years else []
                if rows:
                    ECCV_CACHE.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
            source = "ECVA official pages"
        else:
            rows = _fetch_venue(v, years)
            source = "OpenAlex"
        records.extend(rows)
        stats.append({"key": v["key"], "label": v["label"], "kind": v["kind"],
                      "count": len(rows), "source": source})
        print(f"  {len(rows)} relevant", flush=True)
    # 去重
    seen, final = set(), []
    for r in sorted(records, key=lambda x: (x.get("year", 0), x.get("cited_by_count", 0)), reverse=True):
        key = (r["conference"], r["year"], r["title"].lower())
        if key in seen:
            continue
        seen.add(key)
        final.append(r)
    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "years": years,
        "venues": stats,
        "tracks": [{"key": k, "label": label} for k, label, _ in TRACKS],
        "count": len(final),
        "records": final,
    }
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def merge(venues: list[str], years: list[int] | None = None) -> dict:
    """只重抓指定会议，保留其他会议已有记录。"""
    years = years or YEARS
    data = _load()
    old = [r for r in data.get("records", []) if r.get("conference") not in venues]
    for v in [x for x in VENUES if x["key"] in venues]:
        print(f"[merge] {v['label']} ...", flush=True)
        if v["key"] == "eccv":
            rows = json.loads(ECCV_CACHE.read_text(encoding="utf-8")) if ECCV_CACHE.exists() else _fetch_ecva(2024)
        else:
            rows = _fetch_venue(v, years)
        old.extend(rows)
        print(f"  {len(rows)} relevant", flush=True)
    counts = {}
    for r in old:
        counts[r["conference"]] = counts.get(r["conference"], 0) + 1
    stats = []
    for v in VENUES:
        if v["key"] in counts:
            stats.append({"key": v["key"], "label": v["label"], "kind": v["kind"],
                          "count": counts[v["key"]], "source": "ECVA official pages" if v["key"] == "eccv" else "OpenAlex"})
        else:
            stats.append({"key": v["key"], "label": v["label"], "kind": v["kind"], "count": 0, "source": "OpenAlex"})
    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "years": years,
        "venues": stats,
        "tracks": [{"key": k, "label": label} for k, label, _ in TRACKS],
        "count": len(old),
        "records": old,
    }
    INDEX.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload

