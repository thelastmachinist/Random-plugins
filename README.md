# Random plugins

Small tools and plugins. Each one lives in its own folder under [`tool-repos/`](tool-repos), with a README that says
what it does and how to set it up. The ones listed in [`tools.json`](tools.json) also appear, with one-line installers,
at [afedits.com/toolrepos](https://afedits.com/toolrepos).

## Tools

| Tool | For | What it does |
| --- | --- | --- |
| [Footage Finder](tool-repos/footage-finder) ([setup guide](tool-repos/footage-finder/guide/how-to-set-up.png)) | DaVinci Resolve | Ask your AI (Claude Desktop, Codex, Grok, Meta Muse) for footage: it searches YouTube, you preview the clips in your browser (or on your phone), and the ones you keep download as mp4 into your stock footage folder. |

## Adding a tool

1. Put it in its own folder, `tool-repos/<tool>/`, with a README. Keep everything it needs inside that folder.
2. If it has installers (`install.ps1` for Windows, `install.sh` for Mac), add it to `tools.json`. afedits.com/toolrepos
   picks it up within about 10 minutes and serves its installers at `afedits.com/toolrepos/<id>/install.ps1` and
   `.../install.sh`.
3. Add a row to the table above, with the app it's for.
