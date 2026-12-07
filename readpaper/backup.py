# -*- coding: utf-8 -*-
"""数据快照：笔记、会话、论文数据、推送稿、配置；PDF 采用清单+哈希，不默认复制。"""
from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path

from .paths import CHATS, DATA, DAYS, DIGEST, PAPERS, ROOT, SUMMARIES

BACKUPS = ROOT / "backups"
KEEP = 12


def _copy_tree(src: Path, dst: Path) -> None:
    if src.exists():
        shutil.copytree(src, dst, dirs_exist_ok=True)


def _pdf_manifest() -> list[dict]:
    items = []
    if PAPERS.exists():
        for f in sorted(PAPERS.rglob("*.pdf")):
            h = hashlib.sha256()
            with open(f, "rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    h.update(chunk)
            items.append({
                "path": str(f.relative_to(ROOT)),
                "size": f.stat().st_size,
                "mtime": int(f.stat().st_mtime),
                "sha256": h.hexdigest(),
            })
    return items


def snapshot(tag: str = "manual", with_pdfs: bool = False) -> Path:
    BACKUPS.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dst = BACKUPS / f"{stamp}-{tag}"
    dst.mkdir()
    _copy_tree(SUMMARIES, dst / "summaries")
    _copy_tree(CHATS, dst / "chats")
    _copy_tree(DIGEST, dst / "digest")
    if DAYS.exists():
        _copy_tree(DAYS, dst / "data" / "days")
    for name in ("papers.json", "translations.json", "seen_ids.json", "push_state.json", "selection.json",
                 "reservoir.json", "retrieval_state.json", "conferences.json", "conference_translations.json",
                 "conference_imports.json", "eccv.json", "llm_usage.json"):
        f = DATA / name
        if f.exists():
            (dst / "data").mkdir(exist_ok=True)
            shutil.copy2(f, dst / "data" / name)
    topics = ROOT / "config" / "topics.json"
    if topics.exists():
        (dst / "config").mkdir(exist_ok=True)
        shutil.copy2(topics, dst / "config" / "topics.json")
    if with_pdfs and PAPERS.exists():
        _copy_tree(PAPERS, dst / "papers")
    manifest = {
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "tag": tag,
        "pdfs": _pdf_manifest(),
        "with_pdfs": with_pdfs,
    }
    (dst / "MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    # 只保留最近 KEEP 份
    snaps = sorted([d for d in BACKUPS.iterdir() if d.is_dir()], key=lambda d: d.name)
    for old in snaps[:-KEEP]:
        shutil.rmtree(old, ignore_errors=True)
    return dst


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="manual")
    ap.add_argument("--with-pdfs", action="store_true")
    args = ap.parse_args()
    print(snapshot(args.tag, args.with_pdfs))


if __name__ == "__main__":
    main()
