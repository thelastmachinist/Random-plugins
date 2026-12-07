"""Background download jobs, shared by the AI tools, the preview page and the command line."""

from __future__ import annotations

import threading
import time
from itertools import count
from pathlib import Path

from . import core

_jobs: dict[int, dict] = {}
_ids = count(1)
_lock = threading.Lock()


def start(urls: list[str], folder: Path, max_resolution: int, max_minutes: float | None = None) -> dict:
    """Download urls one after another in a background thread. Returns the job's summary."""
    folder.mkdir(parents=True, exist_ok=True)
    job = {
        "job": next(_ids),
        "folder": str(folder),
        "urls": list(urls),
        "resolution": int(max_resolution),
        "results": [],
        "current": None,
        "status": "downloading",
        "started": time.strftime("%H:%M:%S"),
    }
    with _lock:
        _jobs[job["job"]] = job

    def run() -> None:
        for url in urls:
            with _lock:
                job["current"] = url
            result = core.download(url, folder, max_resolution=max_resolution, max_minutes=max_minutes)
            with _lock:
                job["results"].append(result)
        with _lock:
            job["current"] = None
            job["status"] = "finished"

    threading.Thread(target=run, daemon=True).start()
    return summary(job["job"])


def summary(job_id: int) -> dict | None:
    with _lock:
        j = _jobs.get(job_id)
        if not j:
            return None
        return {
            "job": j["job"],
            "status": j["status"],
            "folder": j["folder"],
            "resolution": j["resolution"],
            "progress": f"{len(j['results'])}/{len(j['urls'])}",
            "current": j["current"],
            "urls": list(j["urls"]),
            "results": [dict(r) for r in j["results"]],
        }


def all_summaries() -> list[dict]:
    with _lock:
        ids = list(_jobs)
    return [s for s in (summary(i) for i in ids) if s]


def report() -> list[dict]:
    """Every job, as the AI is told about it (check_downloads)."""
    out = []
    for j in all_summaries():
        out.append(
            {
                "job": j["job"],
                "status": j["status"],
                "folder": j["folder"],
                "resolution": f"up to {j['resolution']}p",
                "progress": j["progress"],
                "downloaded": [r["file"] for r in j["results"] if r["ok"]],
                "notes": [r["note"] for r in j["results"] if r.get("note")],
                "failed": [{"url": r["url"], "error": r["error"]} for r in j["results"] if not r["ok"]],
            }
        )
    return out
