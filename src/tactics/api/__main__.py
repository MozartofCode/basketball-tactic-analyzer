"""`python -m tactics.api` starts the web app on this computer."""

import argparse
import shutil
import sys
import threading
import webbrowser

import uvicorn

from tactics.api.main import WEB, create_app
from tactics.api.worker import MODELS

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open", action="store_true", help="open the app in the browser")
    args = parser.parse_args()
    missing = [str(p) for p in MODELS.values() if not p.exists()]
    if missing:
        sys.exit(
            f"Missing {', '.join(missing)}. Fetch the published models with "
            "`uv run python scripts/download_models.py`, or see the README to train your own."
        )
    if shutil.which("ffmpeg") is None:
        sys.exit("ffmpeg is not installed.")
    if not WEB.exists():
        sys.exit("The web pages are not built yet. Start the app with ./start.command instead.")
    if args.open:
        threading.Timer(1.5, webbrowser.open, ["http://localhost:8000"]).start()
    uvicorn.run(create_app(), host="127.0.0.1", port=8000)
