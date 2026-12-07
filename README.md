# Random plugins

Small tools and plugins, grouped by the app they're for. Each one has its own README with what it does and how to
set it up. The ones listed in [`tools.json`](tools.json) also appear, with one-line installers, at
[afedits.com/toolrepos](https://afedits.com/toolrepos).

## DaVinci Resolve

| Tool | What it does |
| --- | --- |
| [Footage Finder](davinci%20resolve/footage-finder) | Ask your AI (Claude Desktop, Codex, Grok, Meta Muse) for footage: it searches YouTube, you preview the clips in your browser (or on your phone), and the ones you keep download as mp4 into your stock footage folder. |

## Adding a tool

1. Put it in a folder named after the app it's for, e.g. `davinci resolve/<tool>/`, with a README.
2. If it has installers (`install.ps1` for Windows, `install.sh` for Mac), add it to `tools.json`. afedits.com/toolrepos
   picks it up within about 10 minutes and serves its installers at `afedits.com/toolrepos/<id>/install.ps1` and
   `.../install.sh`.
3. Add a row to the table above.
