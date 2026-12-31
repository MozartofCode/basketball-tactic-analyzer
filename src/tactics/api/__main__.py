"""`python -m tactics.api` starts the web app on this computer."""

import shutil
import sys

import uvicorn

from tactics.api.main import WEB, create_app
from tactics.api.worker import MODELS

if __name__ == "__main__":
    missing = [str(p) for p in MODELS.values() if not p.exists()]
    if missing:
        sys.exit(f"Missing {', '.join(missing)}. See the README for how to train the models.")
    if shutil.which("ffmpeg") is None:
        sys.exit("ffmpeg is not installed.")
    if not WEB.exists():
        sys.exit("The web pages are not built yet. Run: npm --prefix web ci && npm --prefix web run build")
    uvicorn.run(create_app(), host="127.0.0.1", port=8000)
