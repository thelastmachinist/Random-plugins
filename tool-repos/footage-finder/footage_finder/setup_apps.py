"""Connect Footage Finder to the AI apps on this computer, and to cloud AI apps (run by the installers).

Adds a "footage-finder" entry to Claude Desktop's and Codex's settings, whichever are installed. Existing settings are
backed up first and every other entry is left as it was. A settings file that can't be read is not touched.

For cloud AI apps (Grok, Meta Muse...), it registers this PC with afedits.com, sets the link (relay.py) to start at
sign-in, and opens a page where the user signs in to AF Edits to link the PC to their account; AI apps then connect by
signing in to that account.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
import tomllib
from pathlib import Path

from . import autostart, core, relay

NAME = "footage-finder"


# ---------------------------------------------------------------- where the apps keep their settings


def claude_desktop_configs() -> list[Path]:
    """Claude Desktop's settings file, for each install found (the Windows Store version keeps its own)."""
    home = Path.home()
    dirs: list[Path] = []
    if sys.platform == "win32":
        if os.environ.get("APPDATA"):
            dirs.append(Path(os.environ["APPDATA"]) / "Claude")
        if os.environ.get("LOCALAPPDATA"):
            dirs += sorted((Path(os.environ["LOCALAPPDATA"]) / "Packages").glob("Claude_*/LocalCache/Roaming/Claude"))
    elif sys.platform == "darwin":
        dirs.append(home / "Library" / "Application Support" / "Claude")
    else:
        dirs.append(Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "Claude")
    return [d / "claude_desktop_config.json" for d in dirs if d.is_dir()]


def codex_config() -> Path | None:
    """Codex's config.toml, if Codex is installed."""
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    return home / "config.toml" if home.is_dir() else None


# ---------------------------------------------------------------- writing the settings


def _backup(path: Path) -> Path | None:
    if not path.exists():
        return None
    backup = path.with_name(f"{path.name}.backup-{time.strftime('%Y%m%d-%H%M%S')}")
    shutil.copy2(path, backup)
    return backup


def _write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def add_to_claude_desktop(path: Path, entry: dict) -> str:
    data: dict = {}
    if path.exists():
        text = path.read_text(encoding="utf-8-sig")
        try:
            data = json.loads(text) if text.strip() else {}
        except json.JSONDecodeError as e:
            return f"not changed: its settings file isn't valid JSON (line {e.lineno}), so it was left alone"
        if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
            return "not changed: its settings file isn't laid out as expected, so it was left alone"
    _backup(path)
    data.setdefault("mcpServers", {})[NAME] = entry
    _write(path, json.dumps(data, indent=2) + "\n")
    return "connected"


def _toml_str(s: str) -> str:
    return json.dumps(s)  # a JSON string is a valid TOML basic string


def add_to_codex(path: Path, entry: dict) -> str:
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        return f"not changed: its config.toml can't be read ({e}), so it was left alone"
    # Take out an earlier footage-finder section (and its sub-tables), then add the new one at the end.
    header = re.compile(r'^\s*\[\s*mcp_servers\s*\.\s*("footage-finder"|footage-finder)\s*(\.|\])')
    kept, skipping = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("["):
            skipping = bool(header.match(line))
        if not skipping:
            kept.append(line)
    env = ", ".join(f"{k} = {_toml_str(v)}" for k, v in entry["env"].items())
    section = "\n".join(
        [
            f"[mcp_servers.{NAME}]",
            f"command = {_toml_str(entry['command'])}",
            "args = [" + ", ".join(_toml_str(a) for a in entry["args"]) + "]",
            f"env = {{ {env} }}",
        ]
    )
    new = "\n".join(kept).rstrip()
    new = (new + "\n\n" if new else "") + section + "\n"
    try:
        tomllib.loads(new)
    except tomllib.TOMLDecodeError as e:  # shouldn't happen; never leave a broken file behind
        return f"not changed: couldn't add to its config.toml safely ({e})"
    _backup(path)
    _write(path, new)
    return "connected"


# ---------------------------------------------------------------- questions


def _ask(question: str, default: str) -> str:
    try:
        answer = input(f"{question}\n  Press Enter for {default}\n> ").strip()
    except EOFError:
        answer = ""
    if len(answer) >= 2 and answer[0] == answer[-1] and answer[0] in "\"'":
        answer = answer[1:-1]  # a pasted path in quotes (Windows' "Copy as path")
    return answer or default


def _ask_folder(default: Path) -> Path:
    while True:
        answer = _ask("Where's your stock footage folder?", str(default))
        folder = Path(answer).expanduser()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            return folder.resolve()
        except OSError as e:
            print(f"  Can't use that folder ({e.strerror}). Try another.")


def _ask_yes(question: str, default: bool = True) -> bool:
    while True:
        answer = _ask(f"{question} (y/n)", "yes" if default else "no").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("  Type y or n.")


def _enter_pressed(seconds: float) -> bool:
    """Wait up to seconds; True if the user pressed Enter meanwhile."""
    try:
        if sys.platform == "win32":
            import msvcrt

            end = time.monotonic() + seconds
            while time.monotonic() < end:
                while msvcrt.kbhit():
                    if msvcrt.getwch() in "\r\n":
                        return True
                time.sleep(0.1)
            return False
        import select

        if select.select([sys.stdin], [], [], seconds)[0]:
            if sys.stdin.readline():
                return True
            time.sleep(seconds)  # (no keyboard here: stdin is closed)
        return False
    except (OSError, ValueError):
        time.sleep(seconds)
        return False


def _ask_resolution(default: int) -> int:
    while True:
        answer = _ask("Default download resolution: 720, 1080, 1440 or 2160 (4K)? You can change it per download.",
                      str(default))
        answer = answer.lower().rstrip("p").replace("4k", "2160")
        if answer.isdigit() and 144 <= int(answer) <= 4320:
            return int(answer)
        print("  Type a number like 1080.")


# ---------------------------------------------------------------- main


def main() -> None:
    p = argparse.ArgumentParser(prog="footage-finder-setup", description=__doc__.splitlines()[0])
    p.add_argument("--uv", default=os.environ.get("UV") or shutil.which("uv") or "uv",
                   help="full path to uv, used to start the tool")
    p.add_argument("--footage-dir", help="stock footage folder (skips the question)")
    p.add_argument("--res", type=int, help="default resolution (skips the question)")
    p.add_argument("--yes", action="store_true", help="don't ask anything; use defaults for what isn't given")
    p.add_argument("--no-check", action="store_true", help="skip the test search at the end")
    p.add_argument("--cloud", action="store_true", help="set up cloud AI apps without asking")
    p.add_argument("--no-cloud", action="store_true", help="don't set up cloud AI apps (Grok, Meta Muse...)")
    p.add_argument("--server", default=os.environ.get("FOOTAGE_FINDER_SERVER") or relay.SERVER, help=argparse.SUPPRESS)
    p.add_argument("--no-start", action="store_true", help=argparse.SUPPRESS)  # (tests: link, but start nothing)
    args = p.parse_args()

    project = Path(__file__).resolve().parent.parent
    print()
    if args.footage_dir:
        folder = Path(args.footage_dir).expanduser()
        folder.mkdir(parents=True, exist_ok=True)
    elif args.yes:
        folder = core.DEFAULT_FOLDER
        folder.mkdir(parents=True, exist_ok=True)
    else:
        folder = _ask_folder(core.DEFAULT_FOLDER)
    res = args.res or (1080 if args.yes else _ask_resolution(1080))
    cloud = not args.no_cloud and (args.cloud or args.yes or _ask_yes(
        "Use it from cloud AI apps too, like Grok and Meta Muse (and on your phone)? That keeps a small program\n"
        "  running in the background on this PC, connected to afedits.com."))

    entry = {
        "command": args.uv,
        "args": ["run", "--directory", str(project), "footage-finder-mcp"],
        "env": {"FOOTAGE_DIR": str(folder), "FOOTAGE_RES": str(res)},
    }

    print()
    connected: list[str] = []
    skipped: list[str] = []  # found, but its settings couldn't be changed safely
    targets = [("Claude Desktop", c, add_to_claude_desktop) for c in claude_desktop_configs()]
    if codex := codex_config():
        targets.append(("Codex", codex, add_to_codex))
    for app, cfg, add in targets:
        result = add(cfg, entry)
        print(f"{app}: {result}  ({cfg})")
        (connected if result == "connected" else skipped).append(app)

    if not args.no_check:
        print("\nChecking that YouTube search works...", end=" ", flush=True)
        try:
            print("yes." if core.search("ocean waves stock footage", max_results=1) else "it found nothing, oddly.")
        except Exception as e:  # noqa: BLE001 - tell the user, don't fail the install
            print(f"no: {str(e).splitlines()[0][:200]}\n  The tool is installed; try again later or off any VPN.")

    linked, cloud_note = None, None
    if cloud:
        print("\nLinking this PC for cloud AI apps...", end=" ", flush=True)
        try:
            linked = relay.ensure_linked(args.server)
            linked.update(folder=str(folder), resolution=res)
            relay.save_settings(linked)
            print("done.")
        except Exception as e:  # noqa: BLE001 - the rest of the install still works
            why = str(e).splitlines()[0][:200] if isinstance(e, RuntimeError) else type(e).__name__  # (not a URL dump)
            print(f"couldn't reach afedits.com ({why}).")
            cloud_note = "Cloud AI apps aren't set up: run the install line again later to try again."
        if linked and not args.no_start:
            try:
                cloud_note = autostart.install()
            except Exception as e:  # noqa: BLE001
                start = " ".join(f'"{a}"' if " " in a else a for a in autostart.command())
                cloud_note = (f"Couldn't set it to start by itself ({str(e).splitlines()[0][:200]}).\n"
                              f"Start it yourself with: {start}")
        if linked and not linked.get("linked") and not args.yes:
            # the PC belongs to an AF Edits account: the user signs in on the link page and confirms
            print("\nNow link this PC to your AF Edits account. Sign in on the page that "
                  + ("just opened in your browser:" if relay.open_link(linked) else "this link opens:"))
            print(f"  {linked['link_url']}")
            print("Waiting for you to link it... (press Enter to skip; link it later with: footage-finder-relay --link)",
                  end=" ", flush=True)
            try:
                account = relay.wait_linked(linked, pause=_enter_pressed)
            except KeyboardInterrupt:
                account = None
            if account:
                linked.update(linked=True, account=account)
                print("linked.")
            else:
                print("not yet.")

    print(f"\nClips will be saved in: {folder}  (up to {res}p unless you pick otherwise)")
    command = f'"{args.uv}" run --directory "{project}" footage-finder-mcp'
    if connected:
        apps = " and ".join(dict.fromkeys(connected))
        print(f"\nDone. Footage Finder is connected to {apps}.")
        print(f"Quit {apps} completely and open {'them' if len(set(connected)) > 1 else 'it'} again, then ask something like:")
        print('  "Find me clips of rain on a city street at night."')
    for app in dict.fromkeys(a for a in skipped if a not in connected):
        print(f"\n{app} is installed, but its settings file couldn't be changed safely (see above), so it isn't")
        print("connected. Fix or delete that file, then run the installer again.")
    if not targets:
        print("\nNo Claude Desktop or Codex was found on this computer to connect it to." if linked else
              "\nInstalled, but no Claude Desktop or Codex was found on this computer to connect it to.")
        print("To use one, install it (Claude Desktop: claude.ai/download), open it once, then run the installer again.")
        print(f"For another AI app on this computer, add a local MCP server with this command:\n  {command}")
    if linked:
        print("\n" + relay.link_text(linked))
    if cloud_note:
        print(("  " if linked else "\n") + cloud_note.replace("\n", "\n  " if linked else "\n"))


if __name__ == "__main__":
    main()
