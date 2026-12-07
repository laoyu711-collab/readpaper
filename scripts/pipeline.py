# -*- coding: utf-8 -*-
"""
每日论文流水线。

  python scripts/pipeline.py fetch      # 检索近 N 天候选，写 data/candidates.json
  python scripts/pipeline.py finalize   # 按 data/selection.json 下载 PDF、抽取信息、写 data/days/<date>.json
  python scripts/pipeline.py build      # 合并所有日期 -> data/papers.json（Web 端读取）
  python scripts/pipeline.py status     # 查看待翻译/缺失项

设计原则：
  - 抓取与翻译分离：脚本只负责“找论文 + 下载 + 抽文本”，翻译由 agent（或 API）完成，
    翻译结果写进 data/translations.json，finalize/build 时自动合并。
  - 所有网络请求走 arxiv_client（带 UA、限速、重试、缓存）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from arxiv_client import ArxivClient  # noqa: E402
from html_extract import extract_affiliations_pdf, extract_intro_html, fetch_html  # noqa: E402
from pdf_extract import extract_intro, first_pages_text  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from readpaper import reservoir
from readpaper.topics import load_topics  # noqa: E402

DATA = ROOT / "data"

VENUE_RE = re.compile(
    r"(?i)(acl|emnlp|naacl|eacl|coling|neurips|iclr|icml|aaai|ijcai|cvpr|iccv|eccv|"
    r"usenix|ccs|s&p|ieee\s*s&p|ndss|raid|acsac|tifs|tdsc|tmlr|tacl|findings|"
    r"accepted|to\s+appear|camera[- ]ready)"
)
TOP_VENUE_RE = re.compile(
    r"(?i)(accepted\s+(?:at|to)\s+(?:the\s+)?(?:[A-Za-z0-9&.\- ]{0,30})?"
    r"(neurips|iclr|icml|acl|emnlp|naacl|cvpr|usenix|ccs|ieee\s*s&p|ndss)"
    r"|(?:neurips|iclr|icml|acl|emnlp|usenix|ccs|s&p|ndss)\s*20\d\d)"
)


def relevant(keywords: str, title: str, abstract: str) -> bool:
    if not keywords:
        return True
    try:
        return bool(re.search(keywords, f"{title} {abstract}", re.IGNORECASE))
    except re.error:
        # 用户自定义正则写错时不阻断抓取，交给人工精选兜底
        return True


def load_json(path: Path, default):
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


# --------------------------------------------------------------------------- fetch
def score(rec: dict, days_old: int) -> float:
    s = 0.0
    comments = rec.get("comments", "")
    if TOP_VENUE_RE.search(comments):
        s += 40
    elif VENUE_RE.search(comments):
        s += 18
    title = rec.get("title", "").lower()
    for kw, w in [
        ("sok", 8), ("systematization", 8), ("benchmark", 6), ("survey", 5),
        ("position", 4), ("attack", 4), ("defense", 4), ("interpretability", 4),
        ("watermark", 4), ("hallucination", 4), ("agent", 3), ("jailbreak", 3),
    ]:
        if kw in title:
            s += w
    s += max(0, 12 - days_old) * 1.5  # 越新越靠前
    return round(s, 2)


def cmd_fetch(args) -> None:
    cfg = load_topics()
    client = ArxivClient(delay=2.0, cache_dir=str(ROOT / "cache"))
    cfg_policy = reservoir.policy()
    state_path = DATA / "retrieval_state.json"
    state = reservoir.read(state_path, {})
    if not reservoir.search_due(getattr(args, "force", False)):
        print("[fetch] skipped: inventory/search cooldown; reusing candidates")
        return
    today = reservoir.now().date()
    days = args.days
    if days is None:
        last = state.get("succeeded_at")
        if last and state.get("topic_fingerprint") == reservoir.topic_fingerprint():
            days = max(1, (today - datetime.fromisoformat(last).date()).days + cfg_policy["overlap_days"])
        else:
            days = cfg_policy.get("arxiv_window_days", cfg_policy["initial_window_days"])
    start = today - timedelta(days=days)
    state["attempted_at"] = reservoir.now().isoformat()
    reservoir.write(state_path, state)
    failures, successful = [], 0
    seen = set(load_json(DATA / "seen_ids.json", []))
    candidates = {reservoir.canonical(c["arxiv_id"]): c for c in
                  load_json(DATA / "candidates.json", {}).get("candidates", [])}
    fetched_ids = set()
    query_state = state.setdefault("queries", {})

    for d in cfg["directions"]:
        if not d.get("enabled", True):
            continue
        for q in d["queries"]:
            previous = query_state.get(q, {})
            if previous.get("at") and not getattr(args, "force", False):
                elapsed = reservoir.now() - datetime.fromisoformat(previous["at"])
                if elapsed < timedelta(days=cfg_policy["search_interval_days"]):
                    successful += 1
                    continue
            query_start = start
            if previous.get("through") and args.days is None:
                query_start = date.fromisoformat(previous["through"]) - timedelta(days=cfg_policy["overlap_days"])
            print(f"[fetch] {d['key']}: {q}", flush=True)
            try:
                rows = client.search(q, from_date=query_start, to_date=today, size=cfg.get("candidates_per_query", 50))
            except Exception as exc:  # noqa: BLE001
                failures.append({"query": q, "error": str(exc)[:200]})
                print("  ! fail", exc, flush=True)
                continue
            successful += 1
            query_state[q] = {"at": reservoir.now().isoformat(), "through": today.isoformat()}
            for r in rows:
                aid = reservoir.canonical(r["arxiv_id"])
                r["arxiv_id"] = aid
                fetched_ids.add(aid)
                if not relevant(d.get("keywords", ""), r.get("title", ""), r.get("abstract", "")):
                    continue
                if aid in candidates:
                    if d["key"] not in candidates[aid]["topics"]:
                        candidates[aid]["topics"].append(d["key"])
                    continue
                r["topics"] = [d["key"]]
                r["direction_labels"] = [d["label"]]
                candidates[aid] = r

    print(f"[fetch] unique candidates: {len(candidates)}", flush=True)
    # 只对未看过的论文补全 abs 详情，控制请求量
    todo = [a for a in fetched_ids if a not in seen]
    todo.sort(key=lambda a: candidates[a].get("submitted", ""), reverse=True)
    for aid in todo[: cfg.get("abs_fetch_limit", 45)]:
        try:
            abs_rec = client.fetch_abs(aid)
        except Exception as exc:  # noqa: BLE001
            print(f"  ! abs fail {aid}: {exc}", flush=True)
            continue
        c = candidates[aid]
        for k in ("comments", "subjects", "dateline", "journal_ref", "doi"):
            if abs_rec.get(k):
                c[k] = abs_rec[k]
        if abs_rec.get("abstract"):
            c["abstract"] = abs_rec["abstract"]
        if abs_rec.get("authors"):
            c["authors"] = abs_rec["authors"]

    out = []
    for aid, c in candidates.items():
        days_old = 0
        try:
            days_old = (today - date.fromisoformat(c["submitted"])).days if c.get("submitted") else 21
        except ValueError:
            pass
        c["score"] = score(c, days_old)
        c["seen"] = aid in seen
        out.append(c)
    out.sort(key=lambda x: x["score"], reverse=True)
    save_json(DATA / "candidates.json", {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "window": [start.isoformat(), today.isoformat()],
        "count": len(out),
        "candidates": out,
    })
    state.update(failures=failures, successful_queries=successful)
    if successful and not failures:
        state["succeeded_at"] = reservoir.now().isoformat()
        state["topic_fingerprint"] = reservoir.topic_fingerprint()
    reservoir.write(state_path, state)
    print(f"[fetch] saved data/candidates.json ({len(out)}), top:")
    for c in out[:12]:
        print(f"  {c['score']:>4} {c['arxiv_id']} [{','.join(c['topics'])}] {c['title'][:90]}")
        if c.get("comments"):
            print(f"        comments: {c['comments'][:100]}")


# ------------------------------------------------------------------------ finalize
VENUE_WORD_RE = re.compile(
    r"(?i)(accepted|to appear|camera[- ]ready|conference|workshop|symposium|journal|"
    r"neurips|iclr|icml|acl|emnlp|naacl|eacl|cvpr|iccv|usenix|ccs|s&p|ndss|acsac|raid)"
)


def looks_like_venue(comments: str) -> bool:
    return bool(comments and VENUE_WORD_RE.search(comments))


def prepare_record(aid, client):
    aid = reservoir.canonical(aid)
    if not re.fullmatch(r"[0-9]{4}\.[0-9]{4,5}", aid):
        raise ValueError("unsupported arXiv ID")
    prepared = ROOT / "cache" / "prepared" / f"{aid}.json"
    cached = load_json(prepared, {})
    if cached and (ROOT / cached.get("pdf_local", "")).is_file():
        return cached
    translations = load_json(DATA / "translations.json", {})
    rec = client.fetch_abs(aid)
    pdf_path = ROOT / "papers" / "pool" / f"{aid}.pdf"
    client.download_pdf(aid, str(pdf_path))

    intro, kind, truncated = "", "none", False
    html = fetch_html(client, aid)
    if html:
        intro, kind, truncated = extract_intro_html(html)
    if not intro or len(intro) < 400:
        pdf_text = first_pages_text(str(pdf_path), 4)
        intro = extract_intro(pdf_text)
        kind = "pdf"
        if not intro:
            print("  ! intro extraction failed; fill manually", flush=True)
    if truncated and "\n\n" in intro:
        # 截断处落在句/段中间时，回退到最后一个完整段落
        intro = intro.rsplit("\n\n", 1)[0].strip()

    affs = extract_affiliations_pdf(str(pdf_path))
    published = ""
    dm = re.search(r"Submitted on (\d{1,2} \w+ \d{4})", rec.get("dateline", ""))
    if dm:
        try:
            published = datetime.strptime(dm.group(1), "%d %b %Y").date().isoformat()
        except ValueError:
            published = ""
    tr = translations.get(aid, {})
    topics = []
    # topics 从候选表回填
    cand = load_json(DATA / "candidates.json", {}).get("candidates", [])
    for c in cand:
        if c["arxiv_id"] == aid:
            topics = c.get("topics", [])
            break
    if not topics:
        topics = tr.get("topics", [])

    record = {
        "id": aid,
        "arxiv_id": aid,
        "title": rec["title"],
        "title_zh": tr.get("title_zh", ""),
        "authors": rec.get("authors", []),
        "affiliations": tr.get("affiliations", affs),
        "venue": "arXiv preprint（会议归属待官方核验）",
        "venue_claim": rec.get("comments", ""),
        "published": published or tr.get("published", ""),
        "submitted": published,
        "topics": topics,
        "abs_url": rec["abs_url"],
        "pdf_url": rec["pdf_url"],
        "pdf_local": f"papers/pool/{aid}.pdf",
        "has_pdf": True,
        "pdf_optional": False,
        "abstract": rec["abstract"],
        "abstract_zh": tr.get("abstract_zh", ""),
        "intro": intro,
        "intro_zh": tr.get("intro_zh", ""),
        "intro_kind": kind,
        "intro_truncated": truncated,
        "intro_note": tr.get("intro_note", ""),
        "why": tr.get("why", ""),
        "tldr": tr.get("tldr", ""),
        "guide": tr.get("guide", {}),
        "needs_translation": not bool(tr.get("abstract_zh") and tr.get("intro_zh")),
    }
    if not record.get("abstract") or not record.get("intro"):
        raise ValueError("摘要或引言未能提取；保留 PDF，等待补充，不调用 LLM 编造")
    record["doi"] = rec.get("doi", "")
    record["evidence_level"] = "abstract_intro_only"
    record["verification_status"] = "pending"
    # Local full-text extraction is inexpensive; preserve page anchors for later review.
    import fitz
    with fitz.open(pdf_path) as doc:
        pages = [{"page": i + 1, "text": page.get_text()} for i, page in enumerate(doc)]
    save_json(ROOT / "cache" / "fulltext" / f"{aid}.json", {"pages": pages})
    save_json(prepared, record)
    return record


def cmd_finalize(args):
    day = args.date or reservoir.now().date().isoformat()
    date.fromisoformat(day)
    selection = load_json(DATA / "selection.json", {})
    ids = args.ids.split(",") if args.ids else selection.get("ids", [])
    if not ids:
        raise ValueError("no selected IDs")
    translations = load_json(DATA / "translations.json", {})
    old_rows = {p["id"]: p for p in load_json(DATA / "days" / f"{day}.json", [])}
    pool = {p["id"]: p for p in reservoir.read(reservoir.POOL, {"records": []}).get("records", [])}
    client = ArxivClient(delay=2.0, cache_dir=str(ROOT / "cache"))
    records = []
    for aid in ids:
        record = old_rows.get(aid)
        if record is None and aid in pool and not re.fullmatch(r"[0-9]{4}\.[0-9]{4,5}", aid):
            # 顶会元数据导入：无全文也可推荐，等待用户补充 PDF
            record = dict(pool[aid])
            record["has_pdf"] = False
            record["pdf_optional"] = True
            record["pdf_local"] = ""
            record.setdefault("intro", "")
            record.setdefault("abstract", "")
            if not record.get("abstract"):
                raise ValueError(f"{aid} 缺少摘要，无法判断相关性")
        if record is None:
            record = prepare_record(aid, client)
        record = dict(record)
        record.update(translations.get(aid, {}))
        record["needs_translation"] = not bool(record.get("abstract_zh") and record.get("intro_zh"))
        records.append(record)
    reservoir.write(DATA / "days" / f"{day}.json", records)
    seen = set(load_json(DATA / "seen_ids.json", []))
    seen.update(ids)
    reservoir.write(DATA / "seen_ids.json", sorted(seen))
    cmd_build(args)


def cmd_replenish(args):
    # Also used by daily push: local inventory is checked before any search.
    from types import SimpleNamespace
    cfg = reservoir.policy()
    if len(reservoir.available()) >= cfg["low_watermark"] and not getattr(args, "force", False):
        print(json.dumps(reservoir.status(), ensure_ascii=False))
        return
    cmd_fetch(SimpleNamespace(days=None, force=getattr(args, "force", False)))
    pool = reservoir.read(reservoir.POOL, {"records": []})
    existing = pool["records"]
    used = reservoir.delivered()
    for p in existing:
        used.update(reservoir.identities(p))
    candidates = load_json(DATA / "candidates.json", {}).get("candidates", [])
    enabled = {d["key"] for d in load_topics()["directions"] if d.get("enabled", True)}
    candidates = [dict(c, id=c["arxiv_id"]) for c in candidates
                  if not reservoir.identities(c) & used and enabled.intersection(c.get("topics", []))
                  and c.get("title") and c.get("abstract")
                  and not re.search(r"(?i)\b(survey|position paper)\b", c["title"])]
    # Preparation does not assert source eligibility or full-paper review.
    errors = reservoir.read(DATA / "download_failures.json", {})
    from datetime import timezone
    def retryable(c):
        item = errors.get(c["id"], {})
        stamp = item.get("at")
        return not stamp or reservoir.now() - datetime.fromisoformat(stamp) >= timedelta(hours=24)
    candidates = [c for c in candidates if retryable(c)]
    client = ArxivClient(delay=2.0, cache_dir=str(ROOT / "cache"))
    limit = cfg["max_downloads_per_run"]
    for c in reservoir.select(candidates, limit):
        if len(reservoir.available()) >= cfg["target_stock"]:
            break
        try:
            p = prepare_record(c["id"], client)
            p["score"] = c.get("score", 0)
            p["topics"] = c.get("topics", [])
            existing.append(p)
            reservoir.write(reservoir.POOL, pool)
            errors.pop(c["id"], None)
        except Exception as exc:
            errors[c["id"]] = {"at": reservoir.now().isoformat(), "error": str(exc)[:300]}
        reservoir.write(DATA / "download_failures.json", errors)
    print(json.dumps(reservoir.status(), ensure_ascii=False))


def cmd_build(args=None) -> None:
    papers = []
    for f in sorted((DATA / "days").glob("*.json")):
        day = f.stem
        for p in load_json(f, []):
            p["date"] = day
            papers.append(p)
    papers.sort(key=lambda p: (p.get("date", ""), p.get("published", "")), reverse=True)
    save_json(DATA / "papers.json", {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "count": len(papers),
        "papers": papers,
    })
    missing = [p["id"] for p in papers if p.get("needs_translation")]
    print(f"[build] data/papers.json: {len(papers)} papers")
    if missing:
        print(f"[build] 待翻译 {len(missing)}: {', '.join(missing)}")


def cmd_status(args=None) -> None:
    papers = load_json(DATA / "papers.json", {}).get("papers", [])
    print(f"papers: {len(papers)}")
    for p in papers:
        flag = "TODO" if p.get("needs_translation") else " ok "
        print(f"[{flag}] {p.get('date')} {p['id']} {p['title'][:80]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_fetch = sub.add_parser("fetch")
    p_fetch.add_argument("--days", type=int, default=None)
    p_fetch.add_argument("--force", action="store_true")
    p_fetch.set_defaults(func=cmd_fetch)

    p_pool = sub.add_parser("replenish")
    p_pool.add_argument("--force", action="store_true")
    p_pool.set_defaults(func=cmd_replenish)
    sub.add_parser("inventory").set_defaults(func=lambda args: print(json.dumps(reservoir.status(), ensure_ascii=False)))
    p_fin = sub.add_parser("finalize")
    p_fin.add_argument("--ids", default="")
    p_fin.add_argument("--date", default="")
    p_fin.set_defaults(func=cmd_finalize)

    sub.add_parser("build").set_defaults(func=cmd_build)
    sub.add_parser("status").set_defaults(func=cmd_status)
    args = ap.parse_args()
    if args.cmd in ("fetch", "replenish"):
        from readpaper.llm_cache import file_lock
        with file_lock(DATA / "retrieval.lock", timeout=1):
            args.func(args)
    else:
        args.func(args)


if __name__ == "__main__":
    main()
