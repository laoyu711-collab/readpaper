# -*- coding: utf-8 -*-
"""HTTP 层：静态资源、论文 PDF（Range）、论文库/总结/翻译/配置/推送类型 API。"""
from __future__ import annotations

import base64
import json
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import chats, conference, conferences, llm, pdf_upload, reservoir
from .config import load_config, public_config, update_api_settings
from .library import get_summary, load_papers, save_summary, valid_id
from .paths import BACKGROUNDS, ROOT, WEB
from .push import manager as push_manager
from .topics import load_topics, save_topics

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".pdf": "application/pdf",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".woff2": "font/woff2",
    ".md": "text/markdown; charset=utf-8",
}


def list_backgrounds() -> list[dict]:
    items = []
    builtin = WEB / "banners"
    if builtin.exists():
        for f in sorted(builtin.glob("*")):
            if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                items.append({"name": f.name, "url": f"/assets/banners/{f.name}", "builtin": True})
    if BACKGROUNDS.exists():
        for f in sorted(BACKGROUNDS.glob("*")):
            if f.name.startswith("logo-"):
                continue
            if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                items.append({"name": f.name, "url": f"/backgrounds/{f.name}", "builtin": False})
    return items


class Handler(BaseHTTPRequestHandler):
    server_version = "readpaper/1.0"

    # ------------------------------------------------------------------ helpers
    def _json(self, obj, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, message: str, status: int = 400) -> None:
        self._json({"error": message}, status)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0) or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            return {}

    def _safe(self, rel: str) -> Path | None:
        p = (ROOT / rel).resolve()
        try:
            p.relative_to(ROOT)
        except ValueError:
            return None
        return p if p.is_file() else None

    def _serve(self, path: Path) -> None:
        ctype = MIME.get(path.suffix.lower(), "application/octet-stream")
        size = path.stat().st_size
        rng = self.headers.get("Range")
        if rng and path.suffix.lower() == ".pdf":
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                start = int(m.group(1) or 0)
                end = min(int(m.group(2) or size - 1), size - 1)
                if start <= end:
                    self.send_response(206)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                    self.send_header("Content-Length", str(end - start + 1))
                    self.end_headers()
                    with open(path, "rb") as f:
                        f.seek(start)
                        self.wfile.write(f.read(end - start + 1))
                    return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header("Accept-Ranges", "bytes")
        if path.suffix.lower() in (".html", ".css", ".js"):
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        with open(path, "rb") as f:
            self.wfile.write(f.read())

    # --------------------------------------------------------------------- GET
    def do_GET(self) -> None:  # noqa: N802
        u = urlparse(self.path)
        path = u.path
        if path == "/api/papers":
            return self._json(load_papers())
        if path == "/api/config":
            return self._json(public_config(load_config()))
        if path == "/api/topics":
            return self._json(load_topics())
        if path == "/api/preferences":
            return self._json({"policy": reservoir.policy(), "inventory": reservoir.status()})

        if path == "/api/conferences/meta":
            return self._json(conferences.meta())

        if path == "/api/conferences/build/status":
            return self._json(conferences.build_status())

        if path == "/api/conferences":
            qs = parse_qs(urlparse(self.path).query)
            try:
                offset = int((qs.get("offset") or ["0"])[0])
                limit = int((qs.get("limit") or ["60"])[0])
            except ValueError:
                return self._error("invalid pagination", 400)
            return self._json(conferences.query(
                conference=(qs.get("conference") or [""])[0],
                year=(qs.get("year") or [""])[0],
                track=(qs.get("track") or [""])[0],
                q=(qs.get("q") or [""])[0],
                offset=offset, limit=limit,
            ))
        if path == "/api/backgrounds":
            return self._json({"items": list_backgrounds()})
        if path == "/api/push/status":
            return self._json(push_manager.status())
        if path == "/api/summary":
            pid = (parse_qs(u.query).get("id") or [""])[0]
            if not valid_id(pid):
                return self._error("invalid id", 400)
            return self._json({"id": pid, "content": get_summary(pid)})
        if path == "/api/chat":
            pid = (parse_qs(u.query).get("id") or [""])[0]
            if not valid_id(pid):
                return self._error("invalid id", 400)
            try:
                return self._json(chats.load_chat(pid))
            except ValueError as exc:
                return self._error(str(exc), 400)
        if path in ("/", "/index.html"):
            return self._serve(WEB / "index.html")
        if path.startswith("/assets/"):
            f = self._safe("web/" + path[len("/assets/"):])
            if f:
                return self._serve(f)
        if path.startswith("/papers/"):
            f = self._safe(path.lstrip("/"))
            if f:
                return self._serve(f)
        if path.startswith("/backgrounds/"):
            f = self._safe(path.lstrip("/"))
            if f:
                return self._serve(f)
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return None
        return self._error("not found", 404)

    # -------------------------------------------------------------------- POST
    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        body = self._read_json()

        if path == "/api/config":
            return self._json(update_api_settings(body))

        if path == "/api/topics":
            return self._json(save_topics(body))

        if path == "/api/preferences":
            try:
                policy = reservoir.save_policy(body)
            except ValueError as exc:
                return self._error(str(exc), 400)
            return self._json({"policy": policy, "inventory": reservoir.status()})

        if path == "/api/conference/import":
            try:
                record = conference.import_metadata(body)
            except ValueError as exc:
                return self._error(str(exc), 400)
            return self._json({"record": record, "inventory": reservoir.status()})

        if path == "/api/conferences/import":
            try:
                record = conferences.import_to_pool(str(body.get("id", "")))
            except ValueError as exc:
                return self._error(str(exc), 400)
            return self._json({"record": record, "inventory": reservoir.status()})

        if path == "/api/conferences/translate":
            try:
                text = conferences.translate(str(body.get("id", "")))
            except ValueError as exc:
                return self._error(str(exc), 404)
            return self._json({"abstract_zh": text})

        if path == "/api/conferences/build":
            try:
                return self._json(conferences.start_build())
            except Exception as exc:  # noqa: BLE001
                return self._error(f"无法启动抓取：{str(exc)[:300]}", 500)

        if path == "/api/paper/pdf":
            try:
                record = pdf_upload.attach_pdf(str(body.get("id", "")), str(body.get("date", "")), str(body.get("data", "")))
            except ValueError as exc:
                return self._error(str(exc), 400)
            return self._json({"ok": True, "paper": record})

        if path == "/api/backgrounds":
            raw = str(body.get("data", ""))
            m = re.match(r"data:image/(jpeg|jpg|png|webp);base64,(.+)", raw, re.S)
            if not m:
                return self._error("仅支持 jpeg/png/webp 图片", 400)
            ext = "jpg" if m.group(1) in ("jpeg", "jpg") else m.group(1)
            try:
                data = base64.b64decode(m.group(2))
            except Exception:  # noqa: BLE001
                return self._error("图片数据损坏", 400)
            if len(data) > 8 * 1024 * 1024:
                return self._error("图片过大（上限 8MB）", 413)
            BACKGROUNDS.mkdir(exist_ok=True)
            name = f"bg-{int(time.time() * 1000)}.{ext}"
            (BACKGROUNDS / name).write_bytes(data)
            return self._json({"name": name, "url": f"/backgrounds/{name}", "builtin": False})

        if path == "/api/logo":
            raw = str(body.get("data", ""))
            m = re.match(r"data:image/(jpeg|jpg|png|webp|svg\+xml);base64,(.+)", raw, re.S)
            if not m:
                return self._error("仅支持 png/jpg/webp/svg", 400)
            ext = "svg" if m.group(1) == "svg+xml" else ("jpg" if m.group(1) in ("jpeg", "jpg") else m.group(1))
            try:
                data = base64.b64decode(m.group(2))
            except Exception:  # noqa: BLE001
                return self._error("图片数据损坏", 400)
            if len(data) > 4 * 1024 * 1024:
                return self._error("Logo 文件需小于 4MB", 413)
            BACKGROUNDS.mkdir(exist_ok=True)
            name = f"logo-{int(time.time() * 1000)}.{ext}"
            (BACKGROUNDS / name).write_bytes(data)
            return self._json({"url": f"/backgrounds/{name}"})

        if path == "/api/push/start":
            return self._json(push_manager.start(body.get("date") or None))

        if path == "/api/summary":
            pid = str(body.get("id", ""))
            if not valid_id(pid):
                return self._error("invalid id", 400)
            chars = save_summary(pid, str(body.get("content", "")))
            return self._json({"ok": True, "chars": chars})

        if path == "/api/chat":
            pid = str(body.get("id", ""))
            if not valid_id(pid):
                return self._error("invalid id", 400)
            try:
                return self._json(chats.save_chat(pid, body.get("messages", [])))
            except ValueError as exc:
                return self._error(str(exc), 400)

        if path == "/api/translate":
            text = (body.get("text") or "").strip()
            mode = body.get("mode", "translate")
            if not text:
                return self._error("text 为空", 400)
            if len(text) > 12000:
                return self._error("选中文本过长（>12000 字符），请分段", 413)
            paper = None
            if body.get("paper_title"):
                paper = {"title": body["paper_title"], "abstract": body.get("paper_abstract", "")}
            try:
                if mode == "ask":
                    answer = llm.ask(body.get("question") or text, text, paper)
                else:
                    answer = llm.translate(text, paper)
            except llm.LLMError as exc:
                return self._error(str(exc), 503)
            except Exception as exc:  # noqa: BLE001
                return self._error(f"LLM 调用失败：{exc}", 502)
            return self._json({"answer": answer, "model": load_config()["api"].get("model"), "mode": mode})

        return self._error("not found", 404)

    def do_DELETE(self) -> None:  # noqa: N802
        u = urlparse(self.path)
        if u.path == "/api/chat":
            pid = (parse_qs(u.query).get("id") or [""])[0]
            if not valid_id(pid):
                return self._error("invalid id", 400)
            chats.delete_chat(pid)
            return self._json({"ok": True})
        if u.path == "/api/backgrounds":
            name = (parse_qs(u.query).get("name") or [""])[0]
            if not re.fullmatch(r"[a-z0-9._-]+\.(jpg|jpeg|png|webp)", name.lower()):
                return self._error("invalid name", 400)
            f = BACKGROUNDS / name
            if f.exists() and f.parent == BACKGROUNDS:
                f.unlink()
            return self._json({"ok": True})
        return self._error("not found", 404)

    def do_HEAD(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path.startswith("/papers/"):
            f = self._safe(path.lstrip("/"))
            if f:
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Length", str(f.stat().st_size))
                self.end_headers()
                return None
        self.send_response(404)
        self.end_headers()
        return None

    def log_message(self, fmt: str, *args) -> None:
        import sys

        sys.stderr.write("[readpaper] " + fmt % args + "\n")


def run(host: str = "127.0.0.1", port: int | None = None) -> None:
    if port is None:
        port = load_config().get("port", 8765)
    srv = ThreadingHTTPServer((host, int(port)), Handler)
    print(f"readpaper running: http://{host}:{port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
