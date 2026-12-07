# Footage Finder

Ask your AI to "find me videos of cars drifting at night" and it searches YouTube, picks the
good ones and downloads them as mp4 into your stock footage folder. From there, drag them into
DaVinci Resolve's Media Pool.

It's an MCP server, so it plugs into AI apps that support MCP: Claude Desktop, Claude Code,
Codex, Muse Code and others. It uses the AI subscription you already have, with no API keys.
There's also a plain command-line version that works with no AI at all.

Downloads come in as H.264 mp4 at up to 1080p by default, which the free version of Resolve
plays fine.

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

Pick a video number to check that a download works, or just press Enter to quit.

**4. Connect it to your AI app.** Replace the two paths with yours. Forward slashes work on
Windows too. `FOOTAGE_DIR` is your stock footage folder; leave it out to use
`Videos/Stock Footage` in your home folder.

*Claude Desktop:* Settings → Developer → Edit Config, then add:

```json
{
  "mcpServers": {
    "footage-finder": {
      "command": "uv",
      "args": ["run", "--directory", "C:/Users/YOU/Documents/footage-finder", "footage-finder-mcp"],
      "env": { "FOOTAGE_DIR": "C:/Users/YOU/Videos/Stock Footage" }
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
env = { FOOTAGE_DIR = "/Users/YOU/Movies/Stock Footage" }
```

*Other apps:* any app that can add a local (stdio) MCP server. The command is
`uv run --directory PATH/TO/footage-finder footage-finder-mcp`.

## Using it

Just ask, for example:

- "Find me 5 clips of rain on a city street at night and download them."
- "Search for slow motion skateboarding b-roll under 3 minutes, show me what you find."
- "How are the downloads going?"

Files land in your stock footage folder, in a subfolder named after the request. A
`sources.txt` next to them lists where each clip came from.

### Without an AI

```
uv run --directory "PATH/TO/footage-finder" footage-finder "rain city night" -n 10
```

It shows a numbered list. Type the ones you want (`1 3 5`, `2-4` or `all`).

## If something goes wrong

- **"Sign in to confirm you're not a bot"**: YouTube is rate-limiting you. Wait a while, and
  turn off any VPN.
- **Downloads suddenly stop working**: YouTube changes things often. Update the downloader with
  `uv lock --upgrade-package yt-dlp --directory "PATH/TO/footage-finder"`, then restart your AI
  app.
- **A clip won't play in Resolve**: the download result will have said it isn't H.264. Ask the
  AI for a different video.
