"""Command line use without an AI: search, pick from a numbered list, download."""

from __future__ import annotations

import argparse

from . import core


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


def main() -> None:
    p = argparse.ArgumentParser(
        prog="footage-finder",
        description="Search YouTube and download videos as mp4 into your stock footage folder.",
    )
    p.add_argument("query", nargs="+", help="what to search for")
    p.add_argument("-n", "--results", type=int, default=10, help="how many results to show (default 10)")
    p.add_argument("--max-minutes", type=float, default=None, help="hide videos longer than this")
    p.add_argument("--folder", help="subfolder name inside the stock footage folder")
    p.add_argument("--res", type=int, default=1080, help="highest resolution, e.g. 720, 1080, 2160 (default 1080)")
    args = p.parse_args()

    query = " ".join(args.query)
    print(f'Searching YouTube for "{query}"...')
    results = core.search(query, max_results=args.results, max_minutes=args.max_minutes)
    if not results:
        print("Nothing found.")
        return
    for i, r in enumerate(results, 1):
        print(f"{i:>2}. {r['title']}  [{r['duration']}]  {r['channel']}\n    {r['url']}")

    chosen = _pick(input("\nDownload which? (e.g. 1 3 5, 2-4, all; Enter to quit): "), len(results))
    if not chosen:
        return
    folder = core.target_folder(args.folder or query)
    print(f"Saving to {folder}")
    for i in chosen:
        r = results[i]
        print(f"Downloading {r['title']}...")
        out = core.download(r["url"], folder, max_resolution=args.res, max_minutes=None, verbose=True)
        print(f"  saved {out['file']}" if out["ok"] else f"  failed: {out['error']}")
        if out.get("note"):
            print(f"  note: {out['note']}")


if __name__ == "__main__":
    main()
