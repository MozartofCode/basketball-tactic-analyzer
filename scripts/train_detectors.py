"""Fine-tune the detectors: `python scripts/train_detectors.py players|court [--epochs N]`."""

import argparse
import shutil
from pathlib import Path

DATA, MODELS = Path("data/detectors"), Path("models")


def train_players(epochs: int, batch: int, resume: Path | None):
    from rfdetr import RFDETRSmall

    out = Path("runs/players")
    RFDETRSmall().train(
        dataset_dir=str(DATA / "players"), epochs=epochs, batch_size=batch, output_dir=str(out),
        resume=str(resume) if resume else None,
    )  # fmt: skip
    shutil.copy(out / "checkpoint_best_total.pth", MODELS / "players.pth")


def train_court(epochs: int, batch: int, start: Path):
    from ultralytics import YOLO

    from tactics.perception.detect import device

    model = YOLO(str(start))
    # Mosaics would break the court's geometry. Mirroring is safe because flip_idx is set.
    # At the default weight the model never learns which landmarks are visible, and then it cannot
    # tell the two ends of the court apart.
    model.train(
        data=str((DATA / "court/data.yaml").resolve()), epochs=epochs, batch=batch, imgsz=640,
        device=device(), mosaic=0.0, kobj=10.0, project=str(Path("runs").resolve()), name="court",
        exist_ok=True,
    )
    # Ultralytics picks its best epoch without looking at visibility, so keep the last one.
    shutil.copy(Path(model.trainer.last), MODELS / "court.pt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=["players", "court"])
    parser.add_argument("--epochs", type=int)
    parser.add_argument("--start", type=Path, default=MODELS / "yolo11n-pose.pt",
                        help="court weights to continue from")
    parser.add_argument("--resume", type=Path,
                        help="player checkpoint to resume, e.g. runs/players/last.ckpt; memory use "
                             "grows on a Mac, so restarting helps when epochs slow down")
    parser.add_argument("--batch", type=int, default=8)
    args = parser.parse_args()
    MODELS.mkdir(exist_ok=True)
    if args.model == "players":
        train_players(args.epochs or 20, args.batch, args.resume)
    else:
        train_court(args.epochs or 60, args.batch, args.start)
