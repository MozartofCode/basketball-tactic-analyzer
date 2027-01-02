"""Where Vercel finds the website. On your own computer, use ./start.command instead."""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

# One processor core, and a disk where only the temporary folder can be written to.
scratch = Path(tempfile.mkdtemp(prefix="hooplens-tools-"))
os.environ["OMP_NUM_THREADS"] = "1"
for name in ("YOLO_CONFIG_DIR", "MPLCONFIGDIR", "HF_HOME"):
    os.environ.setdefault(name, str(scratch / name.lower()))

if sys.platform == "linux":  # Vercel has no ffmpeg, so put the packaged one where it is looked for
    import imageio_ffmpeg

    (scratch / "ffmpeg").symlink_to(imageio_ffmpeg.get_ffmpeg_exe())
    os.environ["PATH"] = f"{scratch}{os.pathsep}{os.environ.get('PATH', '')}"

from tactics.api.vercel import app as site

app = site
