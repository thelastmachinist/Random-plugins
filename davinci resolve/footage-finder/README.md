# Footage Finder

Ask your AI to "find me videos of cars drifting at night" and it searches YouTube, picks the
good ones and opens a preview page in your browser. Play any of them right there, untick the ones
that aren't what you wanted, pick a resolution and hit Download. They're saved as mp4 into your
stock footage folder. From there, drag them into DaVinci Resolve's Media Pool.

It's an MCP server, so it plugs into AI apps that support MCP: Claude Desktop, Claude Code,
Codex, Muse Code and others. It uses the AI subscription you already have, with no API keys.
There's also a plain command-line version that works with no AI at all.

Downloads come in as H.264 mp4, which the free version of Resolve plays fine. You choose the
resolution on the preview page (480p, 720p, 1080p, 1440p or 4K). If a video isn't available at
that size, you get the closest one below it.

## Install

Have Claude Desktop (or Codex) installed and opened at least once, then paste one line:

- **Windows:** open PowerShell (Start menu, type "PowerShell"), paste this and press Enter:

  ```
  irm https://afedits.com/toolrepos/footage-finder/install.ps1 | iex
  ```

- **Mac:** open Terminal (Spotlight, type "Terminal"), paste this and press Enter:

  ```
  curl -fsSL https://afedits.com/toolrepos/footage-finder/install.sh | bash
  ```

It asks where your stock footage folder is and which resolution to start on, sets everything
up (Python included, a minute or two the first time), and connects itself to Claude Desktop and
Codex, whichever you have. Your existing app settings are backed up first. Then quit the AI app
completely and open it again.

Run the same line again any time to update. That also gets the newest YouTube downloader, which
is the fix when downloads suddenly stop working.

<details>
<summary>Setting it up by hand instead</summary>

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. Put this `footage-finder` folder somewhere permanent and run
   `uv run --directory "PATH/TO/footage-finder" footage-finder-setup`. It does step 4 of the
   installer: asks the two questions and connects Claude Desktop and Codex.
3. For any other app that can add a local (stdio) MCP server, the command is
   `uv run --directory "PATH/TO/footage-finder" footage-finder-mcp`, with the optional settings
   `FOOTAGE_DIR` (stock footage folder) and `FOOTAGE_RES` (starting resolution, e.g. `1080`).

</details>

## Using it

Just ask, for example:

- "Find me clips of rain on a city street at night."
- "Find slow motion skateboarding b-roll under 3 minutes, in 4K."
- "What did I download?"

The preview page opens in your browser. Click a thumbnail to play it, untick what you don't
want, pick the resolution at the bottom and press Download. Each video shows ✓ Saved (or why it
failed) as it finishes. Keep the AI app open until downloads finish.

Files land in your stock footage folder, in a subfolder named after the request. A
`sources.txt` next to them lists where each clip came from.

If you'd rather skip the preview, say so ("just download them") and the AI downloads directly.

### Without an AI

```
uv run --directory "PATH/TO/footage-finder" footage-finder "rain city night" -n 10
```

The installer puts the folder at `%LOCALAPPDATA%\footage-finder` on Windows and
`~/Library/Application Support/footage-finder` on a Mac.

It opens the same preview page. Add `--res 720` (or `2160` for 4K) to change the starting
resolution. Add `--no-preview` to pick by number in the terminal instead (`1 3 5`, `2-4` or
`all`).

## If something goes wrong

- **"Sign in to confirm you're not a bot"**: YouTube is rate-limiting you. Wait a while, and
  turn off any VPN.
- **Downloads suddenly stop working**: YouTube changes things often. Run the install line again
  to get the newest downloader, then restart your AI app.
- **The preview page didn't open**: copy the link the AI (or the terminal) gives you into your
  browser.
- **A video says "unavailable" in the preview**: some uploaders block playing their videos on
  other sites. Use the "YouTube ↗" link on that card to watch it there.
- **A clip won't play in Resolve**: the download result will have said it isn't H.264. Ask the
  AI for a different video.
