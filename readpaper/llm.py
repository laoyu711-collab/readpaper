# -*- coding: utf-8 -*-
"""LLM 调用：OpenAI 兼容与 Anthropic Messages 两种协议。"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from .config import api_key, load_config

SYSTEM_TRANSLATE = (
    "你是一名严谨的计算机科学学术翻译，服务于 LLM/Agent 安全研究者。"
    "请把用户给出的英文论文文本翻译成准确、通顺的简体中文："
    "保留技术术语的通行译法，首次出现时可用括号标注英文原词；"
    "保留公式、变量名、模型名、数据集名、引用标记（如 [12]、et al.）不译；"
    "不要添加原文没有的解释或评论，不要总结，只输出译文。"
)

SYSTEM_ASK = (
    "你是 LLM 与 Agent 安全领域的资深研究助手，熟悉可解释性、表征工程、越狱、"
    "幻觉、AIGC 检测、水印与智能体安全。请基于用户提供的论文语境，用简体中文回答；"
    "回答要具体、可核查，区分论文原话与你的推断。若问题只是要求翻译，则直接给出忠实译文。"
)


class LLMError(RuntimeError):
    pass


def _post(url: str, headers: dict, body: dict, timeout: int) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            from .llm_cache import note_usage
            note_usage(payload)
            return payload
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")[:500]
        raise LLMError(f"LLM 接口返回 {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise LLMError(f"无法连接 LLM 接口：{exc.reason}") from exc


def _chat_uncached(messages: list[dict], cfg: dict | None = None, max_tokens: int | None = None) -> str:
    cfg = cfg or load_config()
    api = cfg["api"]
    key = api_key(cfg)
    base = (api.get("base_url") or "").rstrip("/")
    if not base:
        raise LLMError("尚未配置 LLM API 地址（config.json 的 api.base_url）")
    is_local = any(h in base for h in ("127.0.0.1", "localhost", "0.0.0.0"))
    if not key and not is_local:
        raise LLMError("尚未配置 API Key：请在设置中填入，或设置环境变量 " + api.get("api_key_env", ""))

    protocol = (api.get("protocol") or "openai").lower()
    timeout = api.get("timeout", 120)
    limit = max_tokens or api.get("max_tokens", 4096)
    if protocol == "anthropic":
        # 兼容常见的 /v3 后缀；Anthropic 端点为 base + /v1/messages
        if base.endswith("/v3"):
            base = base[: -len("/v3")].rstrip("/")
        system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
        chat_messages = [m for m in messages if m.get("role") != "system"]
        body = {
            "model": api.get("model"),
            "max_tokens": limit,
            "temperature": api.get("temperature", 0.2),
            "messages": chat_messages,
        }
        if system:
            body["system"] = system
        payload = _post(
            base + "/v1/messages",
            {
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01",
                "x-api-key": key,
            },
            body,
            timeout,
        )
        blocks = payload.get("content", [])
        text = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
        if not text:
            raise LLMError(f"LLM 未返回文本（stop_reason={payload.get('stop_reason')}）")
        return text

    body = {
        "model": api.get("model"),
        "messages": messages,
        "temperature": api.get("temperature", 0.2),
        "max_tokens": limit,
        "stream": False,
    }
    payload = _post(
        base + "/chat/completions",
        {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})},
        body,
        timeout,
    )
    try:
        content = payload["choices"][0]["message"].get("content") or ""
    except (KeyError, IndexError) as exc:
        raise LLMError(f"LLM 响应格式异常：{str(payload)[:300]}") from exc
    if not content.strip():
        raise LLMError("LLM 返回了空内容（可能 max_tokens 不足）；请在设置中调大 max_tokens")
    return content.strip()


def chat(messages: list[dict], cfg: dict | None = None, max_tokens: int | None = None,
         purpose: str = "interactive") -> str:
    from .llm_cache import invoke
    cfg = cfg or load_config()
    limit = max_tokens or cfg["api"].get("max_tokens", 4096)
    try:
        return invoke(messages, cfg, limit, purpose,
                      lambda: _chat_uncached(messages, cfg, limit))
    except LLMError:
        raise
    except Exception as exc:
        raise LLMError(str(exc)) from exc


def translate(text: str, paper: dict | None = None) -> str:
    ctx = f"论文标题：{paper['title']}\n摘要：{paper.get('abstract','')[:2000]}\n" if paper else ""
    return chat([
        {"role": "system", "content": SYSTEM_TRANSLATE},
        {"role": "user", "content": f"{ctx}请翻译以下文本：\n{text}"},
    ])


def ask(question: str, selected: str = "", paper: dict | None = None) -> str:
    ctx = f"论文标题：{paper['title']}\n摘要：{paper.get('abstract','')[:2000]}\n" if paper else ""
    body = f"{ctx}用户选中的原文/译文：\n{selected or '（未选中）'}\n\n用户的问题：{question}"
    return chat([
        {"role": "system", "content": SYSTEM_ASK},
        {"role": "user", "content": body},
    ])
