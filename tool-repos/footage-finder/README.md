# Footage Finder

> **New to this? Follow the step-by-step guide at [afedits.com/toolrepos/footage-finder](https://afedits.com/toolrepos/footage-finder).**
> It walks through setting it up on Windows (or a Mac) and using it from Grok or Meta Muse, with no coding, and has
> Copy buttons for each line you need. The same guide as a picture: [guide/how-to-set-up.png](guide/how-to-set-up.png).

Ask your AI to "find me videos of cars drifting at night" and it searches YouTube, picks the
good ones and opens a preview page in your browser. Play any of them right there, untick the ones
that aren't what you wanted, pick a resolution and hit Download. They're saved as mp4 into your
stock footage folder. From there, drag them into DaVinci Resolve's Media Pool.

It's an MCP server, so it plugs into AI apps that support MCP: Claude Desktop, Claude Code and
Codex on your computer, and cloud apps like Grok and Meta Muse (also from your phone) through
afedits.com. It uses the AI subscription you already have, with no API keys. There's also a plain
command-line version that works with no AI at all.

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

It asks where your stock footage folder is, which resolution to start on, and whether you want
it in cloud AI apps too (see below). It sets everything up (Python included, a minute or two the
first time) and connects itself to Claude Desktop and Codex, whichever you have. Your existing app
settings are backed up first. Then quit the AI app completely and open it again.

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

## Grok, Meta Muse and other cloud AI apps

Cloud AI apps can't reach a program on your computer, so this goes through afedits.com: a small
program runs in the background on your computer and keeps a connection open to afedits.com. When
you ask Grok or Muse for footage, the request goes to afedits.com, your computer does the search
and the download, and the answer goes back. The videos still download straight from YouTube to
your computer; afedits.com only passes the messages along.

The [guide](https://afedits.com/toolrepos/footage-finder) shows every step below.

It uses your AF Edits account: AI apps can only reach your computer by signing in to the same
account it's linked to. (AF Edits is invite only: ask whoever sent you Footage Finder for an
invite if you don't have an account.)

Say yes when the installer asks about cloud AI apps. It opens a page in your browser: sign in to
AF Edits and press Link to link this computer to your account. Then add Footage Finder to your AI
app as a custom connector with this address, and sign in with your AF Edits account when it asks:

```
https://afedits.com/toolrepos/footage-finder/mcp
```

- **Grok:** go to grok.com/connectors, choose New connector, then Custom, paste the address,
  then sign in.
- **ChatGPT, claude.ai and others:** add a custom connector with the address and sign in.
- **Meta Muse:** it takes a key instead of signing in. Make one on your Footage Finder page,
  [afedits.com/toolrepos/footage-finder/account](https://afedits.com/toolrepos/footage-finder/account),
  and give Muse the address and the key. Then switch on all of Footage Finder's tools in the
  connector's settings: Muse only uses the ones that are on.

The preview link the AI gives you opens on your phone or any computer. Press Download there and
the clips download to your computer. Your computer has to be on and awake for any of this.
The background program starts by itself when you sign in.

Your Footage Finder page lists your linked computers (unlink one there) and makes Muse keys.
Disconnect AI apps and keys in AF Edits Settings, Connected AI apps. To link this computer again
(or see these steps), run the install line again, or:

```
uv run --directory "PATH/TO/footage-finder" footage-finder-relay --link
```

`--unlink` disconnects your computer and stops the background program starting at sign-in. Its
log is in `%APPDATA%\footage-finder\relay.log` on Windows and `~/.config/footage-finder/relay.log`
on a Mac.

## In an AI's own sandbox, or a script

It also runs where there's no browser and nobody to type, like the sandbox an AI app runs code in. It needs Python 3.10 or
newer and nothing else (it brings its own ffmpeg):

```
pip install "git+https://github.com/thelastmachinist/random-plugins#subdirectory=tool-repos/footage-finder"
footage-finder --check
footage-finder "rain city night b-roll" --max-minutes 5 --json
footage-finder "rain city night b-roll" --max-minutes 5 --pick "1 3"
footage-finder --url "https://www.youtube.com/watch?v=VIDEO" --from 0:10 --to 0:15 --res 720
```

- `--check` says whether it works there. Many sandboxes block YouTube, and it says what to do about that.
- `--from` and `--to` fetch only that stretch, so a few seconds of a ten-hour video take half a minute.
- `FOOTAGE_DIR=./clips` sets where files go. `--json` makes the answer easy to read for a program. It ends with 0 when everything
  was saved, 1 when something wasn't and 2 when YouTube can't be reached.
- `python -m footage_finder` is the same thing where `footage-finder` isn't on PATH.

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
- **Grok or Muse says Footage Finder isn't running on your PC**: turn the computer on or wake it
  up. If it still says so, run the install line again (it restarts the background program).
  On a Mac, check System Settings > General > Login Items: "python" must be allowed in the
  background.
- **A video says "unavailable" in the preview**: some uploaders block playing their videos on
  other sites. Use the "YouTube ↗" link on that card to watch it there.
- **A clip won't play in Resolve**: the download result will have said it isn't H.264. Ask the
  AI for a different video.
