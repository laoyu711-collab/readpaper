"""Local supply policy. No network or LLM calls in selection/status."""
from __future__ import annotations
import hashlib
import json
import re
import os
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from .paths import DATA, ROOT, DAYS, SEEN
from .topics import load_topics

POLICY = ROOT / 'config' / 'retrieval.json'
POOL = DATA / 'reservoir.json'
DEFAULTS = dict(daily_count=5, target_stock=50, low_watermark=20,
                search_interval_days=7, search_cooldown_hours=24,
                initial_window_days=90, arxiv_window_days=90, overlap_days=2,
                max_downloads_per_run=60, auto_llm_calls_per_day=15,
                llm_failure_cooldown_minutes=30,
                institutions=[], conferences=[], prefer_conference=True, allow_no_pdf=True)
INT_KEYS = ('daily_count', 'target_stock', 'low_watermark', 'search_interval_days',
            'search_cooldown_hours', 'initial_window_days', 'arxiv_window_days',
            'overlap_days', 'max_downloads_per_run', 'auto_llm_calls_per_day',
            'llm_failure_cooldown_minutes')

def now():
    return datetime.now(timezone(timedelta(hours=8)))

def read(path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding='utf-8'))

def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as out:
            json.dump(obj, out, ensure_ascii=False, indent=2)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def policy():
    cfg = {**DEFAULTS, **read(POLICY, {})}
    for k in INT_KEYS:
        if type(cfg.get(k)) is not int or cfg[k] < 1:
            raise ValueError(f'invalid retrieval policy: {k}')
    if cfg['daily_count'] > cfg['low_watermark'] or cfg['low_watermark'] > cfg['target_stock']:
        raise ValueError('daily_count <= low_watermark <= target_stock required')
    if cfg.get('arxiv_window_days', 0) < 1:
        raise ValueError('arxiv_window_days must be >= 1')
    return cfg


def normalize_institutions(items):
    out = []
    for item in items or []:
        if isinstance(item, str):
            name = item.strip()
            aliases = []
        elif isinstance(item, dict):
            name = str(item.get('name', '')).strip()
            aliases = [str(a).strip() for a in item.get('aliases', []) if str(a).strip()]
        else:
            continue
        if name:
            out.append({'name': name[:120], 'aliases': aliases[:10]})
    return out[:80]


def save_policy(payload: dict):
    current = read(POLICY, {})
    for k in list(DEFAULTS):
        if k in payload:
            current[k] = payload[k]
    current['institutions'] = normalize_institutions(current.get('institutions', []))
    current['conferences'] = [str(x).strip()[:80] for x in current.get('conferences', []) if str(x).strip()][:40]
    current['prefer_conference'] = bool(current.get('prefer_conference', True))
    current['allow_no_pdf'] = bool(current.get('allow_no_pdf', True))
    write(POLICY, current)
    return policy()

def canonical(aid):
    return re.sub(r'v\d+$', '', str(aid))


CONFERENCE_ALIASES = {
    'ieee s&p': ['s&p', 'ieee symposium on security and privacy', 'oakland'],
    'acm ccs': ['ccs', 'computer and communications security'],
    'usenix security': ['usenix security', 'usenix'],
    'ndss': ['ndss', 'network and distributed system security'],
    'neurips': ['neurips', 'nips'],
    'iclr': ['iclr'], 'icml': ['icml'], 'acl': ['acl'], 'emnlp': ['emnlp'],
    'naacl': ['naacl'], 'aaai': ['aaai'], 'ijcai': ['ijcai'],
    'cvpr': ['cvpr'], 'iccv': ['iccv'], 'eccv': ['eccv'],
}


def _matches(text: str, names: list[str]) -> bool:
    low = (text or '').lower()
    for name in names:
        n = str(name).strip()
        if not n:
            continue
        keys = [n.lower()] + CONFERENCE_ALIASES.get(n.lower(), [])
        if any(k in low for k in keys):
            return True
    return False


def institution_bonus(p: dict) -> float:
    cfg = policy()
    names = []
    for inst in cfg.get('institutions', []):
        names.append(inst.get('name', ''))
        names.extend(inst.get('aliases', []))
    if not names:
        return 0.0
    text = ' '.join((p.get('affiliations') or []) + (p.get('authors') or []))
    return 12.0 if _matches(text, names) else 0.0


def conference_bonus(p: dict) -> float:
    cfg = policy()
    if not cfg.get('prefer_conference', True):
        return 0.0
    text = f"{p.get('venue', '')} {p.get('venue_claim', '')}"
    return 8.0 if _matches(text, cfg.get('conferences', [])) else 0.0

def identities(p):
    keys = set()
    aid = p.get('arxiv_id') or p.get('id')
    if aid:
        keys.add('arxiv:' + canonical(aid))
    if p.get('doi'):
        keys.add('doi:' + p['doi'].lower().removeprefix('https://doi.org/'))
    title = re.sub(r'[^\w]', '', p.get('title', '').lower())
    if title:
        keys.add('title:' + title)
    return keys

def delivered():
    keys = {'arxiv:' + canonical(x) for x in read(SEEN, [])}
    for f in DAYS.glob('*.json'):
        for p in read(f, []):
            keys.update(identities(p))
    return keys

def available():
    cfg = policy()
    used = delivered()
    enabled = {d['key'] for d in load_topics()['directions'] if d.get('enabled', True)}
    out = []
    for p in read(POOL, {}).get('records', []):
        if identities(p) & used or not enabled.intersection(p.get('topics', [])):
            continue
        if p.get('withdrawn') or p.get('excluded'):
            continue
        rel = p.get('pdf_local') or ''
        pdf = (ROOT / rel).resolve() if rel else None
        has_pdf = bool(pdf and pdf.is_file() and pdf.is_relative_to(ROOT.resolve()))
        if not has_pdf and not (cfg.get('allow_no_pdf', True) and p.get('pdf_optional') and p.get('abstract')):
            continue
        rec = dict(p)
        rec['has_pdf'] = has_pdf
        out.append(rec)
        used.update(identities(p))
    return out

def select(records, count, existing=()):
    """2 Agent + 2 others + flexible; history-weighted topic coverage."""
    history = Counter()
    for f in sorted(DAYS.glob('*.json'))[-7:]:
        for p in read(f, []):
            history.update(p.get('topics', []))
    used = set()
    for p in existing:
        used.update(identities(p))
        history.update(p.get('topics', []))
    selected = []
    agent_count = sum('agent_security' in p.get('topics', []) for p in existing)
    other_count = len(existing) - agent_count
    def rank(p):
        tags = p.get('topics', [])
        return (float(p.get('score', 0)) + institution_bonus(p) + conference_bonus(p)
                - 3 * min((history[t] for t in tags), default=0))
    goals = [True] * max(0, 2-agent_count) + [False] * max(0, 2-other_count)
    while len(selected) < count:
        choices = [p for p in records if not identities(p) & used]
        if not choices:
            break
        goal = goals.pop(0) if goals else None
        subset = [p for p in choices if ('agent_security' in p.get('topics', [])) == goal] if goal is not None else choices
        p = max(subset or choices, key=lambda x: (rank(x), x.get('submitted', ''), x['id']))
        selected.append(p)
        used.update(identities(p))
        history.update(p.get('topics', []))
    return selected

def status():
    cfg = policy()
    recs = available()
    n = len(recs)
    with_pdf = sum(1 for p in recs if p.get('has_pdf'))
    return dict(available=n, with_pdf=with_pdf, without_pdf=n - with_pdf,
                target=cfg['target_stock'], low_watermark=cfg['low_watermark'],
                recommendation_days=n // cfg['daily_count'],
                low=n < cfg['low_watermark'], source='arXiv + conference metadata + local candidates',
                conference_connectors=False, allow_no_pdf=cfg.get('allow_no_pdf', True))

def search_due(force=False):
    cfg = policy()
    state = read(DATA / 'retrieval_state.json', {})
    if force:
        return True
    last = state.get('attempted_at')
    if last and now() - datetime.fromisoformat(last) < timedelta(hours=cfg['search_cooldown_hours']):
        return False
    success = state.get('succeeded_at')
    return (not success or now() - datetime.fromisoformat(success) >= timedelta(days=cfg['search_interval_days'])
            or len(available()) < cfg['low_watermark'])

def topic_fingerprint():
    return hashlib.sha256(json.dumps(load_topics(), sort_keys=True).encode()).hexdigest()
