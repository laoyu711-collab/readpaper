# -*- coding: utf-8 -*-
"""推送类型（研究方向）：加载、校验、保存。用户可在工作台里自定义。"""
from __future__ import annotations

import json
import re

from .paths import TOPICS_PATH

DEFAULT_DIRECTIONS = [
    {
        "key": "interpretability",
        "label": "LLM 可解释性",
        "queries": ["mechanistic interpretability language model", "circuit analysis transformer interpretability"],
        "keywords": r"interpretab|mechanistic|circuit|sparse autoencoder|sae|logit lens|probe|attribution|neuron",
        "enabled": True,
    },
    {
        "key": "representation",
        "label": "表征工程 / 激活引导",
        "queries": ["representation engineering language model", "activation steering language model"],
        "keywords": r"representation|steer|shaping|concept (vector|ablation)|activation (patching|steering)|latent",
        "enabled": True,
    },
    {
        "key": "jailbreak",
        "label": "越狱与红队",
        "queries": ["jailbreak large language model", "red teaming safety alignment llm"],
        "keywords": r"jailbreak|red team|adversarial prompt|safety alignment|refusal|harmful",
        "enabled": True,
    },
    {
        "key": "hallucination",
        "label": "幻觉检测与缓解",
        "queries": ["hallucination large language model detection", "faithfulness hallucination benchmark llm"],
        "keywords": r"hallucin|faithful|factual|grounded|uncertainty",
        "enabled": True,
    },
    {
        "key": "aigc_detection",
        "label": "AIGC 检测",
        "queries": ["AI-generated text detection", "machine-generated text detection benchmark"],
        "keywords": r"ai-generated|machine-generated|synthetic (text|media|image)|generated text|deepfake|detector|provenance",
        "enabled": True,
    },
    {
        "key": "watermark",
        "label": "LLM 水印",
        "queries": ["watermark large language model", "watermarking ai-generated text robustness"],
        "keywords": r"watermark",
        "enabled": True,
    },
    {
        "key": "agent_security",
        "label": "智能体安全",
        "queries": ["agent security prompt injection", "tool-using agent attack defense llm"],
        "keywords": r"prompt injection|agent[^.]{0,40}(security|attack|defen)|tool[^.]{0,40}(attack|poison|security|defen)|mcp|computer-use",
        "enabled": True,
    },
]


def _slug(s: str) -> str:
    s = re.sub(r"[^a-z0-9_]+", "_", (s or "").strip().lower()).strip("_")
    return s or "topic"


def _split_lines(v) -> list[str]:
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in str(v or "").splitlines() if x.strip()]


def normalize(payload: dict) -> dict:
    raw = payload.get("directions") if isinstance(payload, dict) else None
    if not isinstance(raw, list) or not raw:
        raw = DEFAULT_DIRECTIONS
    defaults = {d["key"]: d for d in DEFAULT_DIRECTIONS}
    directions = []
    used = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        key = _slug(item.get("key") or item.get("label") or item.get("label_zh") or "未命名")
        d0 = defaults.get(key, {})
        label = str(item.get("label") or item.get("label_zh") or "").strip()
        if not label or (label == key and d0.get("label")):
            label = d0.get("label") or key
        label = label[:40]
        base, n = key, 1
        while key in used:
            n += 1
            key = f"{base}_{n}"
        used.add(key)
        queries = _split_lines(item.get("queries")) or _split_lines(d0.get("queries"))
        kw = item.get("keywords", "")
        if isinstance(kw, list):
            kw = "|".join(str(x).strip() for x in kw if str(x).strip())
        if not str(kw).strip():
            kw = d0.get("keywords", "")
        directions.append(
            {
                "key": key,
                "label": label,
                "queries": queries[:4],
                "keywords": str(kw).strip(),
                "enabled": bool(item.get("enabled", True)),
            }
        )
    return {
        "directions": directions,
        "candidates_per_query": min(int(payload.get("candidates_per_query", 50) or 50), 100),
        "abs_fetch_limit": min(int(payload.get("abs_fetch_limit", 45) or 45), 80),
    }


def load_topics() -> dict:
    if TOPICS_PATH.exists():
        try:
            return normalize(json.loads(TOPICS_PATH.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            pass
    return normalize({"directions": DEFAULT_DIRECTIONS})


def save_topics(payload: dict) -> dict:
    data = normalize(payload)
    TOPICS_PATH.parent.mkdir(parents=True, exist_ok=True)
    TOPICS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def topic_labels() -> dict[str, str]:
    return {d["key"]: d["label"] for d in load_topics()["directions"]}
