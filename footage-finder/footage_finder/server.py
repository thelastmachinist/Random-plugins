"""MCP server: lets an AI app (Claude Desktop, Codex, ...) search YouTube and download clips."""

from __future__ import annotations

import threading
import time
from itertools import count

from mcp.server.mcpserver import MCPServer

from . import core

INSTRUCTIONS = """\
Finds videos on YouTube and downloads them as mp4 into the user's stock footage folder,
which they import into DaVinci Resolve.

How to work:
- Turn the user's request into a few short YouTube searches, the way a person would type
  them. Adding words like "stock footage", "b-roll", "4k" or "cinematic" helps find clean
  footage instead of vlogs and commentary. Run more than one search when the first is thin.
- Prefer short videos (under about 10 minutes) that look like they are mostly footage.
  Skip compilations with commentary, reaction videos and podcasts unless asked.
- If the user asked you to download, pick the most relevant results and call
  download_videos with a short folder_name describing the request. Otherwise show the list
  (title, channel, length, link) and ask which ones to download.
- Downloads run in the background. Tell the user where the files are going, then use
  check_downloads if they ask how it is going.
"""

mcp = MCPServer("footage-finder", instructions=INSTRUCTIONS)

_jobs: dict[int, dict] = {}
_job_ids = count(1)
_lock = threading.Lock()


@mcp.tool()
def search_youtube(query: str, max_results: int = 10, max_minutes: float | None = None) -> list[dict]:
    """Search YouTube for videos.

    Args:
        query: What to search for, as a person would type it into YouTube.
        max_results: How many results to return (1-50).
        max_minutes: Leave out videos longer than this many minutes.

    Returns title, url, channel, duration and views for each video.
    """
    return core.search(query, max_results=max_results, max_minutes=max_minutes)


@mcp.tool()
def download_videos(
    urls: list[str],
    folder_name: str | None = None,
    max_resolution: int = 1080,
    max_minutes: float = 30,
) -> dict:
    """Download YouTube videos as mp4 into the stock footage folder, in the background.

    Args:
        urls: YouTube video links to download.
        folder_name: Optional subfolder inside the stock footage folder, e.g. "night drifting".
        max_resolution: Highest resolution, as the "p" number: 720, 1080, 2160 (4K).
        max_minutes: Skip videos longer than this, so a long video isn't downloaded by mistake.

    Returns at once with a job id and the folder; the files appear there as each finishes.
    """
    if not urls:
        return {"error": "No links given."}
    folder = core.target_folder(folder_name)
    job_id = next(_job_ids)
    job = {
        "job": job_id,
        "folder": str(folder),
        "total": len(urls),
        "done": [],
        "failed": [],
        "status": "downloading",
        "started": time.strftime("%H:%M:%S"),
    }
    with _lock:
        _jobs[job_id] = job

    def run() -> None:
        for url in urls:
            result = core.download(url, folder, max_resolution=max_resolution, max_minutes=max_minutes)
            with _lock:
                (job["done"] if result["ok"] else job["failed"]).append(result)
        with _lock:
            job["status"] = "finished"

    threading.Thread(target=run, daemon=True).start()
    return {
        "job": job_id,
        "folder": str(folder),
        "message": f"Downloading {len(urls)} video(s) into {folder}. Use check_downloads to see progress.",
    }


@mcp.tool()
def check_downloads() -> list[dict]:
    """Show the progress of downloads started in this session: finished files and any failures."""
    with _lock:
        return [
            {
                "job": j["job"],
                "status": j["status"],
                "folder": j["folder"],
                "progress": f"{len(j['done']) + len(j['failed'])}/{j['total']}",
                "downloaded": [d.get("file") for d in j["done"]],
                "notes": [d["note"] for d in j["done"] if d.get("note")],
                "failed": [{"url": f["url"], "error": f["error"]} for f in j["failed"]],
            }
            for j in _jobs.values()
        ]


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
