"""The app as it runs on Vercel: `uvicorn tactics.api.vercel:app`. See Dockerfile.vercel."""

import os
import shutil
import tempfile
from pathlib import Path

from tactics.api.main import create_app
from tactics.api.online import BlobFiles, Uploads
from tactics.api.worker import load_models

LIBRARY = Path(__file__).parents[3] / "library"


def unpack(library: Path, home: Path) -> Path:
    """The library on a disk that can be written to, which the database needs even to be read."""
    home.mkdir(parents=True, exist_ok=True)
    shutil.copy(library / "app.db", home / "app.db")
    for folder in library.iterdir():
        if folder.is_dir() and not (home / folder.name).exists():
            (home / folder.name).symlink_to(folder.resolve())
    return home


class SignIn:
    """Hands each visitor's request to the file store, which finds its own password in it."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            from vercel.headers import set_headers

            set_headers({k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]})
        await self.app(scope, receive, send)


scratch = Path(tempfile.mkdtemp(prefix="hooplens-"))
connected = any(os.environ.get(name) for name in ("BLOB_STORE_ID", "BLOB_READ_WRITE_TOKEN"))
site = create_app(
    unpack(LIBRARY, scratch / "library"), start_worker=False, online=True,
    uploads=Uploads(BlobFiles(), scratch / "work", load_models) if connected else None,
)  # fmt: skip
app = SignIn(site)
