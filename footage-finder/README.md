# Footage Finder

Ask your AI to "find me videos of cars drifting at night" and it searches YouTube, picks the
good ones and opens a preview page in your browser. Play any of them right there, untick the ones
that aren't what you wanted, pick a resolution and hit Download. They're saved as mp4 into your
stock footage folder. From there, drag them into DaVinci Resolve's Media Pool.

It's an MCP server, so it plugs into AI apps that support MCP: Claude Desktop, Claude Code,
Codex, Muse Code and others. It uses the AI subscription you already have, with no API keys.
There's also a plain command-line version that works with no AI at all.

Downloads come in as H.264 mp4, which the free version of Resolve plays fine. You choose the
resolution on the preview page (up to 480p, 720p, 1080p, 1440p or 4K; 1080p unless you change
the default, see step 4). If a video doesn't come in that size, you get the closest smaller one.

## Setup (once)

**1. Install uv.** uv installs everything else, Python included.

- Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- Mac (Terminal): `curl -LsSf https://astral.sh/uv/install.sh | sh`

Close and reopen the terminal afterwards.

**2. Put this `footage-finder` folder somewhere permanent**, e.g. `Documents/footage-finder`.

**3. Run it once in a terminal** so it installs its parts (takes a minute the first time):

```
uv run --directory "PATH/TO/footage-finder" footage-finder "ocean waves stock footage"
```

A preview page opens in your browser. Download one video to check that it works, then press
Ctrl+C in the terminal to quit.

**4. Connect it to your AI app.** Replace the two paths with yours. Forward slashes work on
Windows too. Both settings are optional:

- `FOOTAGE_DIR`: your stock footage folder. Without it: `Videos/Stock Footage` in your home folder.
- `FOOTAGE_RES`: the resolution the preview page starts on, e.g. `"720"` or `"2160"` for 4K.
  Without it: 1080. You can always change it on the page.

*Claude Desktop:* Settings → Developer → Edit Config, then add:

```json
{
  "mcpServers": {
    "footage-finder": {
      "command": "uv",
      "args": ["run", "--directory", "C:/Users/YOU/Documents/footage-finder", "footage-finder-mcp"],
      "env": { "FOOTAGE_DIR": "C:/Users/YOU/Videos/Stock Footage", "FOOTAGE_RES": "1080" }
    }
  }
}
```

Restart Claude Desktop. On a Mac, if it says it can't find `uv`, run `which uv` in Terminal
and put that full path (like `/Users/YOU/.local/bin/uv`) in place of `"uv"`.

*Codex:* add to `~/.codex/config.toml`:

```toml
[mcp_servers.footage-finder]
command = "uv"
args = ["run", "--directory", "/Users/YOU/Documents/footage-finder", "footage-finder-mcp"]
env = { FOOTAGE_DIR = "/Users/YOU/Movies/Stock Footage", FOOTAGE_RES = "1080" }
```

*Other apps:* any app that can add a local (stdio) MCP server. The command is
`uv run --directory PATH/TO/footage-finder footage-finder-mcp`.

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

It opens the same preview page. Add `--res 720` (or `2160` for 4K) to change the starting
resolution. Add `--no-preview` to pick by number in the terminal instead (`1 3 5`, `2-4` or
`all`).

## If something goes wrong

- **"Sign in to confirm you're not a bot"**: YouTube is rate-limiting you. Wait a while, and
  turn off any VPN.
- **Downloads suddenly stop working**: YouTube changes things often. Update the downloader with
  `uv lock --upgrade-package yt-dlp --directory "PATH/TO/footage-finder"`, then restart your AI
  app.
- **The preview page didn't open**: copy the link the AI (or the terminal) gives you into your
  browser.
- **A video says "unavailable" in the preview**: some uploaders block playing their videos on
  other sites. Use the "YouTube ↗" link on that card to watch it there.
- **A clip won't play in Resolve**: the download result will have said it isn't H.264. Ask the
  AI for a different video.
