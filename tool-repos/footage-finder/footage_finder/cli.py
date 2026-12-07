"""Command line use without an AI: search, check the videos in a preview page, download."""

from __future__ import annotations

import argparse
import time

from . import core, jobs, preview


def _pick(answer: str, n: int) -> list[int]:
    answer = answer.strip().lower()
    if answer in ("a", "all"):
        return list(range(n))
    picked = []
    for part in answer.replace(",", " ").split():
        if "-" in part:
            lo, _, hi = part.partition("-")
            if lo.isdigit() and hi.isdigit():
                picked.extend(i - 1 for i in range(int(lo), int(hi) + 1) if 1 <= i <= n)
        elif part.isdigit() and 1 <= int(part) <= n:
            picked.append(int(part) - 1)
    return list(dict.fromkeys(picked))


def _print_result(r: dict) -> None:
    if r["ok"]:
        print(f"  saved {r['file']}" + (f"\n  note: {r['note']}" if r.get("note") else ""))
    else:
        print(f"  failed: {r['url']}: {r['error']}")


def _with_preview(results: list[dict], folder_name: str, res: int) -> None:
    videos = [core.video_info(r["url"]) for r in results]
    link = preview.create(videos, folder_name=folder_name, resolution=res)
    if preview.open_in_browser(link):
        print("\nOpened the preview in your browser.")
    print(f"Preview: {link}")
    print("Pick the videos and resolution there, then press Download. Ctrl+C to quit.\n")

    shown: dict[int, int] = {}  # job -> results printed so far
    finished: set[int] = set()
    try:
        while True:
            time.sleep(1)
            for job_id in preview.job_ids(link):
                if job_id in finished:
                    continue
                j = jobs.summary(job_id)
                if job_id not in shown:
                    shown[job_id] = 0
                    print(f"Downloading {len(j['urls'])} video(s) at up to {j['resolution']}p into {j['folder']}")
                for r in j["results"][shown[job_id]:]:
                    _print_result(r)
                shown[job_id] = len(j["results"])
                if j["status"] == "finished":
                    finished.add(job_id)
                    print("Done. Pick more in the browser, or press Ctrl+C to quit.\n")
    except KeyboardInterrupt:
        print()


def _without_preview(results: list[dict], folder_name: str, res: int) -> None:
    chosen = _pick(input("\nDownload which? (e.g. 1 3 5, 2-4, all; Enter to quit): "), len(results))
    if not chosen:
        return
    folder = core.target_folder(folder_name)
    print(f"Saving to {folder}")
    for i in chosen:
        print(f"Downloading {results[i]['title']}...")
        _print_result(core.download(results[i]["url"], folder, max_resolution=res, max_minutes=None, verbose=True))


def main() -> None:
    p = argparse.ArgumentParser(
        prog="footage-finder",
        description="Search YouTube and download videos as mp4 into your stock footage folder.",
    )
    p.add_argument("query", nargs="+", help="what to search for")
    p.add_argument("-n", "--results", type=int, default=10, help="how many results to show (default 10)")
    p.add_argument("--max-minutes", type=float, default=None, help="hide videos longer than this")
    p.add_argument("--folder", help="subfolder name inside the stock footage folder")
    p.add_argument(
        "--res", type=int, default=None,
        help="resolution to download, e.g. 720, 1080, 2160 (default 1080, or FOOTAGE_RES)",
    )
    p.add_argument("--no-preview", action="store_true", help="pick by number here instead of in the browser")
    args = p.parse_args()

    query = " ".join(args.query)
    res = args.res or core.default_resolution()
    print(f'Searching YouTube for "{query}"...')
    results = core.search(query, max_results=args.results, max_minutes=args.max_minutes)
    if not results:
        print("Nothing found.")
        return
    for i, r in enumerate(results, 1):
        print(f"{i:>2}. {r['title']}  [{r['duration']}]  {r['channel']}\n    {r['url']}")

    if args.no_preview:
        _without_preview(results, args.folder or query, res)
    else:
        _with_preview(results, args.folder or query, res)


if __name__ == "__main__":
    main()
