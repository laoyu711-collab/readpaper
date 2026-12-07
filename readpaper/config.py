# -*- coding: utf-8 -*-
"""应用配置（LLM 接口、端口）。密钥只存本机。"""
from __future__ import annotations

import copy
import json
import os

from .paths import CONFIG_PATH

DEFAULT_CONFIG = {
    "port": 8765,
    "appearance": {"home_bg": "", "page_bg": "", "logo": ""},
    "api": {
        "protocol": "openai",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "api_key": "",
        "api_key_env": "DEEPSEEK_API_KEY",
        "temperature": 0.2,
        "max_tokens": 4096,
        "timeout": 120,
    },
}


def load_config() -> dict:
    cfg = {}
    if CONFIG_PATH.exists():
        try:
            cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            cfg = {}
    merged = copy.deepcopy(DEFAULT_CONFIG)
    for k, v in cfg.items():
        if k != "api":
            merged[k] = v
    merged["api"].update(cfg.get("api", {}))
    merged["appearance"].update(cfg.get("appearance", {}))
    return merged


def save_config(cfg: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def api_key(cfg: dict) -> str:
    api = cfg["api"]
    return api.get("api_key") or os.environ.get(api.get("api_key_env", ""), "")


def public_config(cfg: dict) -> dict:
    api = cfg["api"]
    app = cfg.get("appearance", {})
    return {
        "protocol": api.get("protocol", "openai"),
        "base_url": api.get("base_url", ""),
        "model": api.get("model", ""),
        "has_key": bool(api_key(cfg)),
        "key_env": api.get("api_key_env", ""),
        "appearance": {
            "home_bg": app.get("home_bg", ""),
            "page_bg": app.get("page_bg", ""),
            "logo": app.get("logo", ""),
        },
    }


def valid_bg_url(url: str) -> bool:
    if not url:
        return True
    if ".." in url:
        return False
    return (url.startswith("/assets/banners/") or url.startswith("/backgrounds/")) and url.lower().endswith(
        (".jpg", ".jpeg", ".png", ".webp", ".svg")
    )


def update_api_settings(body: dict) -> dict:
    cfg = load_config()
    api = cfg["api"]
    for k in ("protocol", "base_url", "model", "api_key", "api_key_env"):
        if k in body and body[k] is not None:
            api[k] = str(body[k]).strip()
    if "max_tokens" in body and body["max_tokens"] is not None:
        try:
            api["max_tokens"] = int(body["max_tokens"])
        except (TypeError, ValueError):
            pass
    appearance = body.get("appearance")
    if isinstance(appearance, dict):
        for k in ("home_bg", "page_bg", "logo"):
            if k in appearance:
                url = str(appearance[k]).strip()
                if valid_bg_url(url):
                    cfg["appearance"][k] = url
    save_config(cfg)
    return public_config(cfg)
