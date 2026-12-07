"""A preview page in the browser: watch the videos, pick which to download and at what resolution.

The page is served from this machine only (127.0.0.1). Each preview gets a random token in
its link, so no other web page can trigger downloads.
"""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources

from . import core, jobs

_previews: dict[str, dict] = {}
_lock = threading.Lock()
_server: ThreadingHTTPServer | None = None


def create(videos: list[dict], folder_name: str | None = None, resolution: int | None = None) -> str:
    """Register a preview of these videos and return its link."""
    token = secrets.token_urlsafe(16)
    with _lock:
        _previews[token] = {
            "videos": [v for v in videos if v.get("url")],
            "folder_name": folder_name,
            "resolution": int(resolution or core.default_resolution()),
            "jobs": [],
        }
    return f"http://127.0.0.1:{_ensure_server()}/p/{token}"


def job_ids(link: str) -> list[int]:
    """The download jobs started from a preview page."""
    token = link.rstrip("/").rsplit("/", 1)[-1]
    with _lock:
        return list(_previews.get(token, {}).get("jobs", []))


def open_in_browser(url: str) -> bool:
    """Open url in the default browser, keeping stdout clean (the MCP connection uses it)."""
    try:
        if sys.platform == "win32":
            os.startfile(url)  # type: ignore[attr-defined]
        else:
            cmd = ["open", url] if sys.platform == "darwin" else ["xdg-open", url]
            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        return True
    except Exception:
        return False


def _ensure_server() -> int:
    global _server
    with _lock:
        if _server is None:
            _server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            _server.daemon_threads = True
            threading.Thread(target=_server.serve_forever, daemon=True).start()
        return _server.server_address[1]


def _page(token: str, preview: dict) -> bytes:
    data = {
        "videos": preview["videos"],
        "folder": str(core.folder_path(preview["folder_name"])),
        "resolution": preview["resolution"],
        "resolutions": core.RESOLUTIONS,
    }
    # Escape "<" so no title can close the <script> tag the data sits in.
    blob = json.dumps(data).replace("<", "\\u003c")
    html = resources.files(__package__).joinpath("preview.html").read_text(encoding="utf-8")
    return html.replace("__DATA__", blob).encode("utf-8")


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:  # keep quiet
        pass

    def _route(self) -> tuple[str | None, dict | None, str]:
        parts = self.path.split("?", 1)[0].strip("/").split("/")
        if len(parts) < 2 or parts[0] != "p":
            return None, None, ""
        token, action = parts[1], (parts[2] if len(parts) > 2 else "")
        with _lock:
            return token, _previews.get(token), action

    def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj) -> None:
        self._send(code, json.dumps(obj).encode("utf-8"))

    def do_GET(self) -> None:
        token, preview, action = self._route()
        if not preview:
            return self._json(404, {"error": "This preview has expired. Ask for a new search."})
        if action == "":
            return self._send(200, _page(token, preview), "text/html; charset=utf-8")
        if action == "status":
            return self._json(200, {"jobs": [jobs.summary(j) for j in preview["jobs"]]})
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        token, preview, action = self._route()
        if not preview or action != "download":
            return self._json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(min(length, 100_000)) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self._json(400, {"error": "bad request"})
        allowed = [v["url"] for v in preview["videos"]]
        urls = [u for u in body.get("urls") or [] if u in allowed]  # only videos on this page
        if not urls:
            return self._json(400, {"error": "Pick at least one video."})
        try:
            res = int(body.get("resolution") or preview["resolution"])
        except (TypeError, ValueError):
            res = preview["resolution"]
        job = jobs.start(urls, core.folder_path(preview["folder_name"]), max_resolution=res)
        with _lock:
            preview["jobs"].append(job["job"])
        self._json(200, job)
