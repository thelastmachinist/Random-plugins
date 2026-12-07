"""MCP server: lets an AI app (Claude Desktop, Codex, ...) search YouTube and download clips."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import core, jobs, preview

INSTRUCTIONS = """\
Finds videos on YouTube and downloads them as mp4 into the user's stock footage folder,
which they import into DaVinci Resolve.

How to work:
- Turn the user's request into a few short YouTube searches, the way a person would type
  them. Adding words like "stock footage", "b-roll", "4k" or "cinematic" helps find clean
  footage instead of vlogs and commentary. Run more than one search when the first is thin.
- Prefer short videos (under about 10 minutes) that look like they are mostly footage.
  Skip compilations with commentary, reaction videos and podcasts unless asked.
- Then call preview_videos with the best candidates (usually 6-12). It opens a page in the
  user's browser where they watch each video, untick what they don't want, choose the
  resolution and start the download themselves. Tell them the page is open (and give the
  link in case it didn't open), and that the download starts from there.
- Only call download_videos directly if the user says to skip the preview.
- If the user names a resolution ("in 4K", "720p is fine"), pass it as resolution.
- Use check_downloads when the user asks what got downloaded or how it is going.
"""

mcp = MCPServer("footage-finder", instructions=INSTRUCTIONS)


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
def preview_videos(urls: list[str], folder_name: str | None = None, resolution: int | None = None) -> dict:
    """Open a preview page in the user's browser so they can check the videos before downloading.

    On the page they can play each video, untick the ones they don't want, pick a resolution
    and press Download. Downloads start from the page, not from this call.

    Args:
        urls: YouTube links to show, usually the best results from search_youtube.
        folder_name: Subfolder in the stock footage folder for these clips, e.g. "night drifting".
        resolution: Resolution to pre-select: 480, 720, 1080, 1440 or 2160 (4K).
            Leave out to use the user's default.
    """
    if not urls:
        return {"error": "No links given."}
    videos = [core.video_info(u) for u in dict.fromkeys(urls)]
    link = preview.create(videos, folder_name=folder_name, resolution=resolution)
    opened = preview.open_in_browser(link)
    return {
        "preview_url": link,
        "opened_in_browser": opened,
        "videos": len(videos),
        "folder": str(core.folder_path(folder_name)),
        "message": (
            "The preview is open in the browser. The user picks the videos and resolution there "
            "and starts the download; use check_downloads to see what they downloaded."
            if opened
            else "Couldn't open the browser. Give the user preview_url to open themselves."
        ),
    }


@mcp.tool()
def download_videos(
    urls: list[str],
    folder_name: str | None = None,
    resolution: int | None = None,
    max_minutes: float = 30,
) -> dict:
    """Download videos straight away, without the preview. Use only if the user asks to skip it.

    Args:
        urls: YouTube video links to download.
        folder_name: Subfolder in the stock footage folder, e.g. "night drifting".
        resolution: Highest resolution: 480, 720, 1080, 1440 or 2160 (4K). Leave out for the
            user's default.
        max_minutes: Skip videos longer than this, so a long video isn't downloaded by mistake.

    Runs in the background and returns at once; the files appear in the folder as each finishes.
    """
    if not urls:
        return {"error": "No links given."}
    res = resolution or core.default_resolution()
    job = jobs.start(list(dict.fromkeys(urls)), core.folder_path(folder_name), res, max_minutes)
    return {
        "job": job["job"],
        "folder": job["folder"],
        "message": f"Downloading {len(job['urls'])} video(s) at up to {res}p into {job['folder']}.",
    }


@mcp.tool()
def check_downloads() -> list[dict]:
    """Show downloads started in this session, from the preview page or download_videos."""
    out = []
    for j in jobs.all_summaries():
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


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
