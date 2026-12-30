"""Fine-tune the detectors: `python scripts/train_detectors.py players|court [--epochs N]`."""

import argparse
import shutil
from pathlib import Path

DATA, MODELS = Path("data/detectors"), Path("models")


def train_players(epochs: int, batch: int):
    from rfdetr import RFDETRSmall

    out = Path("runs/players")
    RFDETRSmall().train(
        dataset_dir=str(DATA / "players"), epochs=epochs, batch_size=batch, output_dir=str(out)
    )
    shutil.copy(out / "checkpoint_best_total.pth", MODELS / "players.pth")


def train_court(epochs: int, batch: int):
    from ultralytics import YOLO

    from tactics.perception.detect import device

    model = YOLO(str(MODELS / "yolo11s-pose.pt"))
    # Mirroring would swap left and right landmarks, and mosaics break the court's geometry.
    model.train(
        data=str((DATA / "court/data.yaml").resolve()), epochs=epochs, batch=batch, imgsz=640,
        device=device(), fliplr=0.0, mosaic=0.0, project=str(Path("runs").resolve()), name="court",
        exist_ok=True,
    )
    shutil.copy(Path(model.trainer.best), MODELS / "court.pt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=["players", "court"])
    parser.add_argument("--epochs", type=int)
    parser.add_argument("--batch", type=int, default=8)
    args = parser.parse_args()
    MODELS.mkdir(exist_ok=True)
    if args.model == "players":
        train_players(args.epochs or 20, args.batch)
    else:
        train_court(args.epochs or 100, args.batch)
