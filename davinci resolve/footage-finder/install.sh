#!/usr/bin/env bash
# Footage Finder installer for Mac (works on Linux too).
#
#   curl -fsSL https://afedits.com/toolrepos/footage-finder/install.sh | bash
#
# Installs uv (which brings its own Python), downloads Footage Finder from
# github.com/thelastmachinist/random-plugins, installs what it needs, and connects it
# to Claude Desktop and/or Codex. Running it again updates to the newest version.
set -euo pipefail

REPO="thelastmachinist/random-plugins"
TOOL_PATH="davinci resolve/footage-finder"
if [ "$(uname -s)" = "Darwin" ]; then
  DEST="$HOME/Library/Application Support/footage-finder"
else
  DEST="${XDG_DATA_HOME:-$HOME/.local/share}/footage-finder"
fi

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[31mInstall failed: %s\033[0m\n' "$*" >&2; exit 1; }

say "Installing Footage Finder..."

# 1. uv
UV="$(command -v uv || true)"
if [ -z "$UV" ]; then
  for c in "$HOME/.local/bin/uv" "$HOME/.cargo/bin/uv"; do
    [ -x "$c" ] && UV="$c" && break
  done
fi
if [ -z "$UV" ]; then
  say "Installing uv (it sets up Python and the rest)..."
  curl -LsSf https://astral.sh/uv/install.sh | sh || fail "couldn't install uv."
  for c in "$HOME/.local/bin/uv" "$HOME/.cargo/bin/uv"; do
    [ -x "$c" ] && UV="$c" && break
  done
  [ -n "$UV" ] || fail "uv was installed but can't be found. Open a new Terminal window and run this again."
fi

# 2. the tool, from the repo's default branch
say "Downloading Footage Finder..."
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
curl -fsSL "https://codeload.github.com/$REPO/tar.gz/HEAD" | tar -xz -C "$TMP" || fail "couldn't download it from GitHub."
SRC="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -n 1)/$TOOL_PATH"
[ -f "$SRC/pyproject.toml" ] || fail "the download didn't contain $TOOL_PATH."
mkdir -p "$DEST"
# Replace the code but keep the installed packages (.venv), so updates are quick.
find "$DEST" -mindepth 1 -maxdepth 1 ! -name .venv -exec rm -rf {} +
cp -R "$SRC/." "$DEST/"

# 3. what it needs (Python, yt-dlp, ffmpeg, ...): a minute or two the first time
say "Installing what it needs (a minute or two the first time)..."
"$UV" sync --directory "$DEST" --quiet || fail "couldn't install its packages."

# 4. connect it to the AI apps. Questions are read from the keyboard, not from this script's pipe.
if { true </dev/tty; } 2>/dev/null; then
  "$UV" run --directory "$DEST" footage-finder-setup --uv "$UV" </dev/tty
else
  "$UV" run --directory "$DEST" footage-finder-setup --uv "$UV" --yes
fi
