"""Command line use without an AI: search, check the videos in a preview page, download."""

from __future__ import annotations

import argparse
import json
import sys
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


def _save(videos: list[dict], folder_name: str, res: int, part: tuple | None, minutes: float | None, as_json: bool = False) -> int:
    """Download these. The exit code: 0 when every one was saved."""
    folder = core.target_folder(folder_name)
    if not as_json:
        print(f"Saving to {folder}")
    done = []
    for v in videos:
        if not as_json:
            print(f"Downloading {v['title']}...")
        r = core.download(v["url"], folder, max_resolution=res, max_minutes=minutes, part=part)
        done.append(r)
        if not as_json:
            _print_result(r)
    if as_json:
        print(json.dumps({"folder": str(folder), "results": done}, ensure_ascii=False, indent=1))
    return 0 if all(r["ok"] for r in done) else 1


def _without_preview(results: list[dict], folder_name: str, res: int, part: tuple | None) -> int:
    try:
        answer = input("\nDownload which? (e.g. 1 3 5, 2-4, all; Enter to quit): ")
    except EOFError:  # (run by a program with nothing to type: the list was what it wanted)
        print('\nTo download from this list, run it again with --pick "1 3".')
        return 0
    chosen = _pick(answer, len(results))
    return _save([results[i] for i in chosen], folder_name, res, part, None) if chosen else 0


def main() -> None:
    p = argparse.ArgumentParser(
        prog="footage-finder",
        description="Search YouTube and download videos as mp4 into your stock footage folder.",
    )
    p.add_argument("query", nargs="*", help="what to search for")
    p.add_argument("-n", "--results", type=int, default=10, help="how many results to show (default 10)")
    p.add_argument("--max-minutes", type=float, default=None, help="hide videos longer than this")
    p.add_argument("--folder", help="subfolder name inside the stock footage folder")
    p.add_argument(
        "--res", type=int, default=None,
        help="resolution to download, e.g. 720, 1080, 2160 (default 1080, or FOOTAGE_RES)",
    )
    p.add_argument("--no-preview", action="store_true", help="pick by number here instead of in the browser")
    for_ai = p.add_argument_group("for scripts and AIs: nothing is asked, no browser opens")
    for_ai.add_argument("--pick", metavar='"1 3"', help="download these from the search, by number (or all)")
    for_ai.add_argument("--url", action="append", metavar="LINK", help="download this video; no search. Can be given more than once")
    for_ai.add_argument("--from", dest="start", metavar="1:30", help="only from here in the video, so a long one is quick")
    for_ai.add_argument("--to", dest="end", metavar="1:40", help="to here")
    for_ai.add_argument("--json", action="store_true", help="answer in JSON")
    for_ai.add_argument("--check", action="store_true", help="say what works here: YouTube, ffmpeg, the folder")
    args = p.parse_args()

    if args.check:
        c = core.check()
        ok = c["youtube"] is True and c["video_files"] is True and c["ffmpeg"] is True
        if args.json:
            print(json.dumps(c | {"ok": ok} | ({} if ok else {"what_to_do": core.BLOCKED}), indent=1))
        else:
            for k, v in c.items():
                print(f"{k}: {'ok' if v is True else v}")
            print("It works here." if ok else core.BLOCKED)
        sys.exit(0 if ok else 2)

    query = " ".join(args.query)
    res = args.res or core.default_resolution()
    part = None
    if args.start or args.end:
        try:
            a = core.seconds(args.start or "0")
            part = (a, core.seconds(args.end) if args.end else a + 10)
        except ValueError:
            p.error("--from and --to are times, like 90 or 1:30")
        if part[1] <= part[0]:
            p.error("--to has to come after --from")
    # (a script that doesn't say how long gets nothing over half an hour by accident)
    minutes = args.max_minutes or 30

    if args.url:
        sys.exit(_save([core.video_info(u) for u in args.url], args.folder or query or "clips", res, part, minutes, args.json))
    if not query:
        p.error("say what to search for, or give --url")

    if not args.json:
        print(f'Searching YouTube for "{query}"...')
    try:
        results = core.search(query, max_results=args.results, max_minutes=args.max_minutes)
    except core.Unreachable as e:
        print(json.dumps({"error": str(e)}) if args.json else f"\n{e}", file=sys.stdout if args.json else sys.stderr)
        sys.exit(2)
    if args.pick:
        chosen = _pick(args.pick, len(results))
        if not chosen:
            p.error(f"--pick is numbers from 1 to {len(results)}, or all")
        sys.exit(_save([results[i] for i in chosen], args.folder or query, res, part, minutes, args.json))
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
        return
    if not results:
        print("Nothing found.")
        return
    for i, r in enumerate(results, 1):
        print(f"{i:>2}. {r['title']}  [{r['duration']}]  {r['channel']}\n    {r['url']}")

    if args.no_preview or not sys.stdin.isatty():
        sys.exit(_without_preview(results, args.folder or query, res, part))
    _with_preview(results, args.folder or query, res)


if __name__ == "__main__":
    main()
