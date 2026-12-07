# -*- coding: utf-8 -*-
"""每篇论文独立的 AI 会话存储。"""
from __future__ import annotations

import json
from datetime import datetime

from .library import valid_id
from .paths import CHATS


def _path(pid: str):
    return CHATS / f"{pid}.json"


def load_chat(pid: str) -> dict:
    if not valid_id(pid):
        raise ValueError("invalid id")
    if _path(pid).exists():
        try:
            data = json.loads(_path(pid).read_text(encoding="utf-8"))
            return {"id": pid, "messages": data.get("messages", []), "updated_at": data.get("updated_at", "")}
        except json.JSONDecodeError:
            pass
    return {"id": pid, "messages": [], "updated_at": ""}


def save_chat(pid: str, messages: list) -> dict:
    if not valid_id(pid):
        raise ValueError("invalid id")
    clean = []
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        if role not in ("user", "assistant"):
            continue
        content = str(m.get("content", ""))[:20000]
        if not content:
            continue
        clean.append({"role": role, "content": content, "ts": str(m.get("ts", ""))[:32]})
    clean = clean[-100:]
    CHATS.mkdir(exist_ok=True)
    payload = {"id": pid, "messages": clean, "updated_at": datetime.now().isoformat(timespec="seconds")}
    _path(pid).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def delete_chat(pid: str) -> None:
    if not valid_id(pid):
        raise ValueError("invalid id")
    p = _path(pid)
    if p.exists():
        p.unlink()
