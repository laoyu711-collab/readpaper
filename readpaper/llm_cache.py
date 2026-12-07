"""Content-addressed LLM results, failure cooldown and process-safe call budget."""
import hashlib
import json
import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from . import reservoir
from .paths import CACHE, DATA

_guard = threading.Lock()
_usage = threading.local()

def note_usage(payload):
    _usage.value = payload.get('usage') or {}

@contextmanager
def file_lock(path, timeout=5):
    path.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            if time.monotonic() - started > timeout:
                raise RuntimeError('LLM lock busy; retry later (no duplicate call)')
            time.sleep(.1)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)

def invoke(messages, cfg, max_tokens, purpose, call):
    # No keys or raw source text in the usage ledger/cache key payload.
    api = cfg['api']
    identity = {k: api.get(k) for k in ('model', 'base_url', 'protocol', 'temperature')}
    raw = json.dumps([identity, max_tokens, purpose, messages], sort_keys=True, ensure_ascii=False)
    key = hashlib.sha256(raw.encode()).hexdigest()
    path = CACHE / 'llm_results' / f'{key}.json'
    with file_lock(path.with_suffix('.lock')):
        cached = reservoir.read(path, {})
        if cached.get('text'):
            return cached['text']
        failure = cached.get('failed_at')
        if failure and reservoir.now() - datetime.fromisoformat(failure) < timedelta(minutes=reservoir.policy()['llm_failure_cooldown_minutes']):
            raise RuntimeError('LLM request in failure cooldown; no new billed call')
        ledger = DATA / 'llm_usage.json'
        with _guard, file_lock(DATA / 'llm_usage.lock'):
            usage = reservoir.read(ledger, {})
            day = reservoir.now().date().isoformat()
            row = usage.setdefault(day, {'automatic_calls': 0, 'interactive_calls': 0, 'events': []})
            auto = purpose.startswith('auto:')
            if auto and row['automatic_calls'] >= reservoir.policy()['auto_llm_calls_per_day']:
                raise RuntimeError('Automatic LLM daily call budget exhausted; resume tomorrow')
            row['automatic_calls' if auto else 'interactive_calls'] += 1
            row['events'].append({'key': key, 'purpose': purpose, 'model': api.get('model'),
                                  'at': reservoir.now().isoformat(), 'status': 'started',
                                  'input_chars': sum(len(m.get('content', '')) for m in messages),
                                  'output_token_limit': max_tokens})
            reservoir.write(ledger, usage)
        try:
            _usage.value = {}
            text = call()
            reservoir.write(path, {'text': text, 'at': reservoir.now().isoformat()})
            result = 'succeeded'
        except Exception:
            reservoir.write(path, {'failed_at': reservoir.now().isoformat()})
            result = 'failed'
            raise
        finally:
            with _guard, file_lock(DATA / 'llm_usage.lock'):
                usage = reservoir.read(ledger, {})
                for event in reversed(usage[day]['events']):
                    if event['key'] == key and event['status'] == 'started':
                        event['status'] = result
                        event['usage'] = getattr(_usage, 'value', {})
                        break
                reservoir.write(ledger, usage)
        return text
