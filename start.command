#!/bin/bash
# Double-click this file, or run ./start.command, to open the app.
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

if curl -s --max-time 2 http://localhost:8000/api/examples >/dev/null; then
  echo "The app is already running."
  open http://localhost:8000
  exit
fi
for tool in uv npm ffmpeg; do
  if ! command -v "$tool" >/dev/null; then
    echo "$tool is missing. Install everything the app needs with:"
    echo "  brew install uv node ffmpeg"
    exit 1
  fi
done
if [ ! -d web/node_modules ]; then
  echo "Setting up. This happens once and can take a few minutes."
  npm --prefix web ci --silent || exit 1
fi
if [ ! -d web/dist ] || [ -n "$(find web/src web/index.html -newer web/dist/index.html 2>/dev/null)" ]; then
  npm --prefix web run --silent build || exit 1
fi
if [ ! -f models/players.pth ] || [ ! -f models/court.pt ] || [ ! -f models/plays.pt ]; then
  echo "Downloading the trained models, about 135 MB. This happens once."
  uv run python scripts/download_models.py || exit 1
fi
echo "Opening http://localhost:8000. Keep this window open while you use the app."
uv run python -m tactics.api --open
