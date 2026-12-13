"""Search YouTube and download videos as mp4 with yt-dlp.

Nothing here writes to stdout: the MCP server talks to the AI app over stdout,
so all yt-dlp output goes to stderr.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import yt_dlp
from yt_dlp.utils import download_range_func, match_filter_func

# Macs call the videos folder "Movies"; Windows and Linux call it "Videos".
DEFAULT_FOLDER = Path.home() / ("Movies" if sys.platform == "darwin" else "Videos") / "Stock Footage"
_WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


RESOLUTIONS = [480, 720, 1080, 1440, 2160]

# Videos seen in searches, so a preview can show their title and thumbnail.
_seen: dict[str, dict] = {}


def default_resolution() -> int:
    """FOOTAGE_RES if set (e.g. 720, 1080, 2160), else 1080."""
    try:
        return int(os.environ.get("FOOTAGE_RES", "").lower().rstrip("p") or 1080)
    except ValueError:
        return 1080


def footage_dir() -> Path:
    """The stock footage folder: FOOTAGE_DIR if set, else Stock Footage in ~/Videos (~/Movies on a Mac)."""
    path = Path(os.environ.get("FOOTAGE_DIR") or DEFAULT_FOLDER).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


class _StderrLogger:
    def __init__(self, verbose: bool = False):
        self.verbose = verbose

    def debug(self, msg: str) -> None:
        if self.verbose and not msg.startswith("[debug] "):
            print(msg, file=sys.stderr)

    def info(self, msg: str) -> None:
        if self.verbose:
            print(msg, file=sys.stderr)

    def warning(self, msg: str) -> None:
        print(msg, file=sys.stderr)

    def error(self, msg: str) -> None:
        print(msg, file=sys.stderr)


def _ffmpeg_path() -> str:
    """System ffmpeg if installed, otherwise the copy bundled with imageio-ffmpeg."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg

    bundled = Path(imageio_ffmpeg.get_ffmpeg_exe())
    # It's called ffmpeg-linux-x86_64-v7 or the like, and parts of yt-dlp only look for "ffmpeg" on PATH.
    # So it gets that name in a folder of its own, and the folder goes on this program's PATH.
    name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    for home in (Path(tempfile.gettempdir()), Path.home() / ".cache"):
        named = home / "footage-finder-bin" / name
        try:
            named.parent.mkdir(parents=True, exist_ok=True)
            if not named.exists() or named.stat().st_size != bundled.stat().st_size:
                named.unlink(missing_ok=True)
                try:
                    named.symlink_to(bundled)
                except OSError:
                    shutil.copy2(bundled, named)
            os.environ["PATH"] = f"{named.parent}{os.pathsep}{os.environ.get('PATH', '')}"
            return str(named)
        except OSError:
            continue
    return str(bundled)


def _js_runtimes() -> dict:
    """YouTube needs a JavaScript runtime; use the deno installed with this package."""
    try:
        from deno import find_deno_bin

        return {"deno": {"path": find_deno_bin()}}
    except Exception:
        return {"deno": {}}  # fall back to a deno on PATH, if any


def _base_opts(verbose: bool = False) -> dict:
    return {
        "logger": _StderrLogger(verbose),
        "quiet": True,
        "no_warnings": not verbose,
        "noprogress": True,
        "js_runtimes": _js_runtimes(),
    }


def _fmt_duration(seconds) -> str:
    if not seconds:
        return "unknown"
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def search(query: str, max_results: int = 10, max_minutes: float | None = None) -> list[dict]:
    """Search YouTube. Returns title, url, channel, duration and views for each result."""
    max_results = max(1, min(int(max_results), 50))
    # Fetch extra when filtering by length, so the filter still leaves enough results.
    fetch = min(max_results * 8, 100) if max_minutes else max_results
    opts = _base_opts() | {"extract_flat": "in_playlist", "skip_download": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch{fetch}:{query}", download=False)
    except Exception as e:
        raise Unreachable(_short_error(e)) from None
    if not (info or {}).get("entries") and check()["youtube"] is not True:
        raise Unreachable(BLOCKED)  # (yt-dlp calls that "nothing found")

    results = []
    for entry in (info or {}).get("entries") or []:
        if not entry:
            continue
        duration = entry.get("duration")
        if max_minutes and duration and duration > max_minutes * 60:
            continue
        vid = entry.get("id")
        video = {
            "title": entry.get("title"),
            "url": entry.get("url") or f"https://www.youtube.com/watch?v={vid}",
            "channel": entry.get("channel") or entry.get("uploader"),
            "duration": _fmt_duration(duration),
            "duration_seconds": duration,
            "views": entry.get("view_count"),
        }
        _seen[video["url"]] = video | {"id": vid, "thumbnail": _thumbnail(entry)}
        results.append(video)
        if len(results) >= max_results:
            break
    return results


def _thumbnail(entry: dict) -> str | None:
    """A 16:9 thumbnail around 720px wide, or YouTube's standard medium one."""
    thumbs = [t for t in entry.get("thumbnails") or [] if t.get("url")]
    sized = [t for t in thumbs if (t.get("width") or 0) <= 720]
    if sized:
        return max(sized, key=lambda t: t.get("width") or 0)["url"]
    vid = entry.get("id")
    return f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg" if vid else None


def video_id(url: str) -> str | None:
    m = re.search(r"(?:v=|youtu\.be/|/shorts/|/embed/|/live/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def video_info(url: str) -> dict:
    """What we know about a video: from an earlier search, or just what the link gives."""
    if url in _seen:
        return dict(_seen[url])
    vid = video_id(url)
    return {
        "title": url,
        "url": url,
        "channel": None,
        "duration": "unknown",
        "views": None,
        "id": vid,
        "thumbnail": f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg" if vid else None,
    }


def safe_folder_name(name: str | None) -> str | None:
    """Turn a free-text name into a folder name that is valid on Windows and Mac."""
    if not name:
        return None
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")[:80].strip(" .")
    if cleaned.split(".")[0].upper() in _WINDOWS_RESERVED:
        cleaned = f"{cleaned}_"
    return cleaned or None


def folder_path(folder_name: str | None = None) -> Path:
    """Where downloads for folder_name go, without creating it yet."""
    name = safe_folder_name(folder_name)
    return footage_dir() / name if name else footage_dir()


def target_folder(folder_name: str | None = None) -> Path:
    folder = folder_path(folder_name)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _download_opts(folder: Path, max_resolution: int, max_minutes: float | None, verbose: bool, part: tuple | None = None) -> dict:
    opts = _base_opts(verbose) | {
        # H.264 + AAC first: DaVinci Resolve (free) plays it reliably. Then anything that merges to mp4.
        "format": "bv*[vcodec^=avc1]+ba[acodec^=mp4a]/b[vcodec^=avc1]/bv*+ba/b",
        # "res" is the short side, so 1080 means 1080p for vertical videos too. Picks the best at or
        # below it, or the smallest above it when nothing is that small.
        "format_sort": [f"res:{int(max_resolution)}"],
        "merge_output_format": "mp4",
        "ffmpeg_location": _ffmpeg_path(),
        "outtmpl": str(folder / "%(title).80B [%(id)s].%(ext)s"),
        "noplaylist": True,
        "playlist_items": "1",  # a playlist or channel link downloads one video, not all of them
        "windowsfilenames": True,
        "overwrites": False,
    }
    if part:  # only that stretch is fetched, so a two-hour video costs no more than the seconds that are wanted
        a, b = part
        opts["download_ranges"] = download_range_func(None, [(a, b)])
        opts["force_keyframes_at_cuts"] = True
        opts["outtmpl"] = str(folder / f"%(title).70B [%(id)s] {_stamp(a)}-{_stamp(b)}.%(ext)s")
    elif max_minutes:
        opts["match_filter"] = match_filter_func(f"duration <=? {int(max_minutes * 60)}")
    return opts


def _stamp(t: float) -> str:
    return f"{int(t) // 60}m{int(t) % 60:02d}s"


def seconds(text: str) -> float:
    """1:30, 90 or 1:02:03 as seconds."""
    out = 0.0
    for p in str(text).strip().split(":"):
        out = out * 60 + float(p)
    return out


def download(
    url: str,
    folder: Path,
    max_resolution: int = 1080,
    max_minutes: float | None = 30,
    verbose: bool = False,
    part: tuple | None = None,
) -> dict:
    """Download one video into folder as mp4, or only part of it: (from, to) in seconds. Never raises; returns a result dict."""
    opts = _download_opts(folder, max_resolution, max_minutes, verbose, part)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except Exception as e:  # yt-dlp raises DownloadError with a readable message
        return {"url": url, "ok": False, "error": _short_error(e)}

    if info and info.get("_type") == "playlist":
        entries = [e for e in info.get("entries") or [] if e]
        info = entries[0] if entries else None
    downloads = (info or {}).get("requested_downloads") or []
    filepath = downloads and (downloads[0].get("filepath") or downloads[0].get("_filename"))
    if not filepath or not Path(filepath).exists():
        reason = "skipped"
        if max_minutes and ((info or {}).get("duration") or 0) > max_minutes * 60:
            reason = f"skipped: longer than {max_minutes:g} minutes"
        return {"url": url, "ok": False, "error": reason}

    path = Path(filepath)
    vcodec = info.get("vcodec") or downloads[0].get("vcodec") or ""
    _log_source(folder, info.get("title"), info.get("webpage_url") or url)
    result = {
        "url": url,
        "ok": True,
        "title": info.get("title"),
        "file": str(path),
        "duration": _fmt_duration(info.get("duration")),
        "resolution": info.get("resolution"),
    }
    if vcodec and not vcodec.startswith("avc1"):
        result["note"] = f"Video codec is {vcodec}, not H.264; it may not play in DaVinci Resolve (free)."
    return result


BLOCKED = (
    "This computer can't reach YouTube: its network settings block it. That's normal in an AI app's own sandbox. "
    "Ways round it: if the app lets its person allow sites for code (claude.ai has that under Settings, Capabilities), allow youtube.com, "
    "googlevideo.com and ytimg.com with everything under them; or run Footage Finder on the person's own computer, where the AI can "
    "use it through https://afedits.com/toolrepos/footage-finder. For free footage with no YouTube: https://afedits.com/ai"
)
_BLOCKED_SIGNS = ("403 forbidden", "tunnel connection failed", "proxyerror", "unable to connect to proxy", "name resolution",
                  "name or service not known", "getaddrinfo", "network is unreachable", "connection refused", "connection reset", "host_not_allowed",
                  "nodename nor servname", "no address associated", "certificate verify failed", "timed out")


class Unreachable(Exception):
    """YouTube can't be reached from here at all."""


def check() -> dict:
    """What works here: {youtube, video_files, ffmpeg, python, folder}. Each is True, or what's wrong with it."""
    import requests

    def reach(url: str):
        try:
            code = requests.get(url, timeout=12, stream=True).status_code
            return True if code < 400 or code == 404 else f"blocked here (HTTP {code})"
        except Exception as e:
            return f"can't be reached ({type(e).__name__})"

    out = {"python": sys.version.split()[0], "youtube": reach("https://www.youtube.com/robots.txt"),
           "video_files": reach("https://redirector.googlevideo.com/robots.txt")}
    try:
        out["ffmpeg"] = bool(_ffmpeg_path())
    except Exception as e:
        out["ffmpeg"] = f"missing: {e}"
    try:
        out["folder"] = str(footage_dir())
    except OSError as e:
        out["folder"] = f"can't be written: {e}. Set FOOTAGE_DIR to a folder that can"
    return out


def _short_error(e: Exception) -> str:
    msg = str(e).replace("ERROR: ", "").strip()
    if "not a bot" in msg or "Sign in to confirm" in msg:
        return (
            "YouTube asked to confirm this isn't a bot. It does that to servers and AI sandboxes, and trying again there rarely helps: "
            "run Footage Finder on a home computer instead (https://afedits.com/toolrepos/footage-finder). On one already, it's "
            "usually temporary; try later, without a VPN."
        )
    if any(s in msg.lower() for s in _BLOCKED_SIGNS) and check()["youtube"] is not True:
        return BLOCKED
    return msg.splitlines()[0][:300] if msg else type(e).__name__


def _log_source(folder: Path, title: str | None, url: str) -> None:
    """Keep a list of where each clip came from, next to the clips."""
    log = folder / "sources.txt"
    try:
        if log.exists() and f"\t{url}\n" in log.read_text(encoding="utf-8"):
            return
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"{title}\t{url}\n")
    except OSError:
        pass
