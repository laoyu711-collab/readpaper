# -*- coding: utf-8 -*-
"""所有运行期路径的唯一来源。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DATA = ROOT / "data"
PAPERS = ROOT / "papers"
SUMMARIES = ROOT / "summaries"
CHATS = ROOT / "chats"
DIGEST = ROOT / "digest"
BACKGROUNDS = ROOT / "backgrounds"
CACHE = ROOT / "cache"
CONFIG_PATH = ROOT / "config.json"
TOPICS_PATH = ROOT / "config" / "topics.json"
PAPERS_INDEX = DATA / "papers.json"
TRANSLATIONS = DATA / "translations.json"
DAYS = DATA / "days"
SEEN = DATA / "seen_ids.json"
CANDIDATES = DATA / "candidates.json"
