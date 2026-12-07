"""Footage Finder for cloud AI apps (Grok, Meta Muse, ChatGPT, claude.ai): the part that runs on this PC.

Cloud AI apps can't reach a program on a PC, so they connect to afedits.com instead, and this program keeps asking
afedits.com for work. Each thing the AI asks for (search YouTube, make a preview page, download, how are the downloads
going) is done here on this PC, and the answer goes back. Videos download from YouTube straight to this PC; afedits.com
only passes the messages along.

The PC belongs to an AF Edits account: setup opens a link where the user signs in to AF Edits and confirms, and AI apps
reach it only by signing in to that same account (or, for Meta Muse, with a key made on the account's Footage Finder
page). There's no address or key that works on its own.

It runs in the background, started when the user signs in (autostart.py), as `python -m footage_finder.relay`. Its
settings, its registration with afedits.com and its log are in settings_dir().

    footage-finder-relay              run it here in the foreground (Ctrl+C stops it)
    footage-finder-relay --link       link this PC to your AF Edits account, or show how to connect AI apps
    footage-finder-relay --unlink     disconnect this PC from afedits.com and stop starting at sign-in
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import platform
import re
import secrets
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from logging.handlers import RotatingFileHandler
from pathlib import Path

import requests

from . import core, jobs, preview

SERVER = "https://afedits.com"
BASE = "/toolrepos/footage-finder"
VERSION = "1.0"
POLL_TIMEOUT = 45  # the site holds an ask for up to ~20 s
MAX_URLS = 30
_NOT_SAVED = ("link_url", "linked", "account")  # what afedits.com says now, not settings

log = logging.getLogger("footage_finder.relay")

_YOUTUBE = re.compile(
    r"^https?://(?:(?:www\.|m\.|music\.)?youtube\.com/(?:watch\?(?:[^#]*&)?v=|shorts/|live/|embed/)|youtu\.be/)"
    r"[A-Za-z0-9_-]{11}(?![A-Za-z0-9_-])"
)


# ---------------------------------------------------------------- settings


def settings_dir() -> Path:
    """Kept apart from the program's own folder, which the installer replaces on each update."""
    if os.environ.get("FOOTAGE_FINDER_HOME"):
        return Path(os.environ["FOOTAGE_FINDER_HOME"])
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "footage-finder"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "footage-finder"


def settings_file() -> Path:
    return settings_dir() / "relay.json"


def load_settings() -> dict:
    try:
        data = json.loads(settings_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(s: dict) -> None:
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    keep = {k: v for k, v in s.items() if k not in _NOT_SAVED}
    tmp.write_text(json.dumps(keep, indent=2) + "\n", encoding="utf-8")
    if sys.platform != "win32":
        os.chmod(tmp, 0o600)  # it holds this PC's secret
    os.replace(tmp, path)


def _platform_label() -> str:
    return {"win32": "Windows", "darwin": "Mac"}.get(sys.platform, platform.system() or "PC")


def _post(server: str, path: str, body: dict, secret: str | None = None, timeout: float = 20) -> requests.Response:
    headers = {"User-Agent": f"Footage Finder/{VERSION}"}
    if secret:
        headers["Authorization"] = f"Bearer {secret}"
    return requests.post(f"{server.rstrip('/')}{BASE}/pc/{path}", json=body, headers=headers, timeout=timeout)


def _answer(r: requests.Response) -> dict:
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400 or not isinstance(data, dict):
        msg = data.get("message") if isinstance(data, dict) else None
        raise RuntimeError(msg or f"afedits.com answered {r.status_code}")
    return data


def ensure_linked(server: str = SERVER) -> dict:
    """This PC's registration with afedits.com, made now if it has none (or afedits.com no longer knows it), with what
    afedits.com says about it: linked (to an AF Edits account), account (its name) and link_url (a link that works
    once, for an hour, to link it)."""
    server = server.rstrip("/")
    s = load_settings()
    for k in ("key", "connector_url"):  # (the connector keys of the first version: gone)
        s.pop(k, None)
    if s.get("pc_secret") and s.get("server") == server:
        r = _post(server, "link", {}, s["pc_secret"])
        if r.status_code != 401:
            data = _answer(r)
            s["mcp_url"] = data["mcp_url"]
            save_settings(s)
            return s | data
    data = _answer(_post(server, "register", {"platform": _platform_label()}))
    s.update(server=server, pc_secret=data["pc_secret"], mcp_url=data["mcp_url"])
    save_settings(s)
    return s | data


def link_status(s: dict) -> dict:
    """{linked, account, mcp_url} as afedits.com has it now."""
    return _answer(_post(s["server"], "status", {}, s["pc_secret"]))


def wait_linked(s: dict, minutes: float = 15, pause=None) -> str | None:
    """Wait for the user to link this PC on the page; the account's name, or None if they didn't in time. pause(seconds)
    waits between checks, and stops the wait by returning True (setup: the user pressed Enter)."""
    pause = pause or (lambda seconds: time.sleep(seconds) or False)
    end = time.monotonic() + minutes * 60
    while time.monotonic() < end:
        if pause(3):
            return None
        try:
            st = link_status(s)
        except (requests.RequestException, RuntimeError):
            continue
        if st.get("linked"):
            return st.get("account") or "your account"
    return None


def open_link(s: dict) -> bool:
    """Open the link page in the browser (only a link page on afedits.com itself)."""
    link, server = s.get("link_url"), (s.get("server") or SERVER).rstrip("/")
    if isinstance(link, str) and link.startswith(f"{server}{BASE}/link/") and re.fullmatch(r"[\x21-\x7e]{1,300}", link):
        return preview.open_in_browser(link)
    return False


def unlink(s: dict) -> None:
    _answer(_post(s["server"], "unlink", {}, s["pc_secret"]))
    for k in ("pc_secret", "mcp_url"):
        s.pop(k, None)
    save_settings(s)


def link_text(s: dict) -> str:
    """How to finish: link this PC (if it isn't), then connect AI apps by signing in to AF Edits."""
    server = s.get("server") or SERVER
    mcp_url = s.get("mcp_url") or f"{server}{BASE}/mcp"
    lines = ["Cloud AI apps (Grok, Meta Muse, ChatGPT, claude.ai, also on your phone):"]
    if s.get("linked"):
        lines.append(f"  This PC is linked to the AF Edits account {s.get('account') or ''}".rstrip() + ".")
    else:
        lines += ["  First link this PC to your AF Edits account: open this link and sign in (it works once, for an hour):",
                  f"    {s.get('link_url') or '(run: footage-finder-relay --link)'}"]
    lines += [
        f"  {'Add' if s.get('linked') else 'Then add'} Footage Finder to the AI app as a custom connector with this address, and sign",
        "  in with the same AF Edits account when it asks:",
        f"    {mcp_url}",
        "  Grok: grok.com/connectors > New connector > Custom, paste the address, then sign in.",
        "  Meta Muse takes a key instead of signing in: make one on your Footage Finder page,",
        f"    {server}{BASE}/account",
        "    then give Muse the address and the key, and switch on all of Footage Finder's tools in its settings.",
        "  Your PC has to be on and awake for it to work.",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- what the AI can ask for


def youtube_urls(value) -> list[str]:
    """The YouTube video links in value (at most MAX_URLS, no repeats). Nothing else is ever downloaded."""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out = [u.strip() for u in value if isinstance(u, str) and len(u.strip()) <= 300 and _YOUTUBE.match(u.strip())]
    return list(dict.fromkeys(out))[:MAX_URLS]


def _number(value, low: float, high: float) -> float | None:
    try:
        return min(max(float(value), low), high) if value is not None else None
    except (TypeError, ValueError):
        return None


def _folder_label(folder: Path) -> str:
    """The folder by its own names only (no user name or full path, for the preview page)."""
    root = core.footage_dir()
    return root.name if folder == root else f"{root.name} / {folder.name}"


def _public_job(j: dict) -> dict:
    """A download job for the preview page: no file paths."""
    keep = ("url", "ok", "resolution", "note", "error")
    return {
        "job": j["job"],
        "status": j["status"],
        "urls": j["urls"],
        "current": j["current"],
        "results": [{k: r[k] for k in keep if r.get(k) is not None} for r in j["results"]],
    }


class Relay:
    def __init__(self, settings: dict):
        self.s = settings
        self.server = settings["server"].rstrip("/")
        self.http = requests.Session()
        self.http.headers.update({"Authorization": f"Bearer {settings['pc_secret']}",
                                  "User-Agent": f"Footage Finder/{VERSION}"})
        self.boot = secrets.token_urlsafe(8)  # the site tells this run's job numbers from the last run's by it
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.stopping = threading.Event()
        self.push_now = threading.Event()
        self._pushed: str | None = None
        self._mtime = self._settings_mtime()
        self.commands = {"search": self.search, "preview": self.preview, "download": self.download, "status": self.status}

    # -- the four requests

    def search(self, a: dict):
        query = str(a.get("query") or "").strip()[:200]
        if not query:
            raise ValueError("No search words given.")
        results = core.search(query, max_results=int(_number(a.get("max_results"), 1, 25) or 10),
                              max_minutes=_number(a.get("max_minutes"), 0.1, 600))
        return [core.video_info(r["url"]) | r for r in results]  # with the id and thumbnail, for preview pages

    def preview(self, a: dict):
        urls = youtube_urls(a.get("urls"))
        if not urls:
            raise ValueError("No YouTube links given.")
        folder = core.folder_path(a.get("folder_name"))
        link = a.get("link")
        opening = bool(self.s.get("open_previews", True) and isinstance(link, str)
                       and link.startswith(f"{self.server}{BASE}/p/") and re.fullmatch(r"[\x21-\x7e]{1,300}", link))
        result = {"videos": [core.video_info(u) for u in urls], "folder": str(folder),
                  "folder_label": _folder_label(folder), "opening": opening}
        # opened once the answer is back, so the page has its videos by then
        return result, (lambda: preview.open_in_browser(link)) if opening else None

    def download(self, a: dict):
        urls = youtube_urls(a.get("urls"))
        if not urls:
            raise ValueError("No YouTube links given.")
        res = int(_number(a.get("resolution"), 144, 4320) or core.default_resolution())
        job = jobs.start(urls, core.folder_path(a.get("folder_name")), res, _number(a.get("max_minutes"), 0.1, 600))
        self.push_now.set()
        return {"job": job["job"], "boot": self.boot, "folder": job["folder"],
                "message": f"Downloading {len(urls)} video(s) at up to {res}p into {job['folder']}."}

    def status(self, a: dict):
        return jobs.report()

    # -- talking to afedits.com

    def _url(self, path: str) -> str:
        return f"{self.server}{BASE}/pc/{path}"

    def _do(self, cmd: dict) -> None:
        kind = cmd.get("kind")
        after = None
        try:
            handler = self.commands.get(kind)
            if not handler:
                raise ValueError(f"This version of Footage Finder can't do {kind!r}; run the install line to update.")
            result = handler(cmd.get("args") if isinstance(cmd.get("args"), dict) else {})
            if isinstance(result, tuple):
                result, after = result
            body = {"id": cmd.get("id"), "ok": True, "result": result}
            log.info("%s: done", kind)
        except Exception as e:  # noqa: BLE001 - every failure goes back to the AI as text
            log.warning("%s failed: %s", kind, e)
            body = {"id": cmd.get("id"), "ok": False, "error": core._short_error(e)}
        for attempt in range(3):
            try:
                self.http.post(self._url("result"), json=body, timeout=20)
                break
            except requests.RequestException:
                time.sleep(2 * (attempt + 1))
        if after:
            time.sleep(0.5)
            after()

    def _push_jobs(self) -> None:
        """Tell afedits.com how the downloads are going whenever that changes (the preview pages show it)."""
        while not self.stopping.is_set():
            self.push_now.wait(1.0)
            self.push_now.clear()
            payload = {"boot": self.boot, "jobs": [_public_job(j) for j in jobs.all_summaries()[-20:]]}
            blob = json.dumps(payload, sort_keys=True)
            if blob == self._pushed:
                continue
            try:
                if self.http.post(self._url("jobs"), json=payload, timeout=15).ok:
                    self._pushed = blob
            except requests.RequestException:
                pass

    def _settings_mtime(self) -> float:
        try:
            return settings_file().stat().st_mtime
        except OSError:
            return 0.0

    def _reload_settings(self) -> None:
        """Setup run again (a new folder or resolution, or registered afresh) while this was running: use the new ones."""
        mtime = self._settings_mtime()
        if mtime != self._mtime:
            self._mtime = mtime
            fresh = load_settings()
            if fresh.get("pc_secret") and fresh.get("server"):  # (unlinked: the next ask is refused and it stops)
                self.s = fresh
                self.server = fresh["server"].rstrip("/")
                self.http.headers["Authorization"] = f"Bearer {fresh['pc_secret']}"
                apply_settings(fresh)

    def run(self) -> int:
        threading.Thread(target=self._push_jobs, daemon=True).start()
        log.info("Footage Finder %s: connecting to %s", VERSION, self.server)
        delay, backoff, connected, linked = 0.0, 2.0, None, None
        while not self.stopping.is_set():
            if delay:
                self.stopping.wait(delay)
            self._reload_settings()
            try:
                r = self.http.post(self._url("poll"), timeout=POLL_TIMEOUT, json={
                    "version": VERSION, "boot": self.boot, "folder_label": core.footage_dir().name,
                    "resolution": core.default_resolution()})
            except requests.RequestException as e:
                if connected is not False:
                    log.warning("Can't reach %s (%s); will keep trying.", self.server, type(e).__name__)
                connected, delay, backoff = False, backoff, min(backoff * 2, 60)
                continue
            if r.status_code == 401:
                log.error("afedits.com doesn't know this PC any more. Run the install line again to link it.")
                return 0  # (0: not started again by itself)
            if r.status_code != 200:
                try:
                    wait = float(r.headers.get("Retry-After") or 0)
                except ValueError:
                    wait = 0
                if connected is not False:
                    log.warning("afedits.com answered %s; will keep trying.", r.status_code)
                connected, delay, backoff = False, min(max(backoff, wait), 600), min(backoff * 2, 300)
                continue
            if connected is not True:
                log.info("Connected. Cloud AI apps can use Footage Finder now.")
            connected, backoff = True, 2.0
            try:
                data = r.json()
            except ValueError:
                data = {}
            if data.get("linked") is False and linked is not False:
                log.warning("This PC isn't linked to an AF Edits account, so no AI app can reach it. "
                            "Run: footage-finder-relay --link")
            linked = data.get("linked")
            for cmd in data.get("commands") or []:
                if isinstance(cmd, dict):
                    self.pool.submit(self._do, cmd)
            delay = _number(data.get("next"), 0, 60) or 0.0
        return 0


# ---------------------------------------------------------------- running it


def apply_settings(s: dict) -> None:
    """The folder and resolution chosen in setup, for core (the AI apps pass them as FOOTAGE_DIR/FOOTAGE_RES)."""
    if s.get("folder"):
        os.environ["FOOTAGE_DIR"] = str(s["folder"])
    if s.get("resolution"):
        os.environ["FOOTAGE_RES"] = str(s["resolution"])


def _setup_logging() -> None:
    # Started at sign-in there's no console (pythonw on Windows): print() and yt-dlp's messages go nowhere.
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    settings_dir().mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(settings_dir() / "relay.log", maxBytes=256_000, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    if sys.stderr.isatty():
        log.addHandler(logging.StreamHandler())
    log.setLevel(logging.INFO)
    threading.excepthook = lambda a: log.error("Unexpected error", exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


def _single_instance():
    """A lock only one copy can hold; None if another copy is running."""
    f = open(settings_dir() / "relay.lock", "a+")
    try:
        if sys.platform == "win32":
            import msvcrt

            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="footage-finder-relay", description=__doc__.splitlines()[0])
    g = p.add_mutually_exclusive_group()
    g.add_argument("--link", action="store_true", help="link this PC to your AF Edits account, or show how to connect AI apps")
    g.add_argument("--unlink", action="store_true", help="disconnect this PC and stop starting at sign-in")
    args = p.parse_args(argv)

    s = load_settings()
    if args.link or args.unlink:
        if not s.get("pc_secret"):
            print("This PC isn't set up for cloud AI apps. Run the Footage Finder install line to set it up.")
            return 1
        try:
            if args.unlink:
                from . import autostart

                unlink(s)
                autostart.remove()
                print("Disconnected. Cloud AI apps can't reach this PC any more.")
                return 0
            secret = s["pc_secret"]
            s = ensure_linked(s.get("server") or SERVER)
        except (requests.RequestException, RuntimeError) as e:
            print(f"Couldn't reach afedits.com: {type(e).__name__ if isinstance(e, requests.RequestException) else e}")
            return 1
        if s["pc_secret"] != secret:  # (afedits.com had forgotten it: registered afresh, so start it again)
            from . import autostart

            try:
                autostart.install()
            except OSError:
                pass
        if not s.get("linked") and open_link(s):
            print("Sign in to AF Edits on the page that just opened in your browser to link this PC.\n")
        print(link_text(s))
        return 0

    _setup_logging()
    lock = _single_instance()
    if lock is None:
        log.info("Already running.")
        return 0
    if not s.get("pc_secret"):
        log.error("This PC isn't linked to afedits.com yet. Run the Footage Finder install line.")
        return 0
    apply_settings(s)
    try:
        return Relay(s).run()
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
