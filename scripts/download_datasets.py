"""Download the detector datasets and prepare splits that never share a game.

Both are Roboflow datasets (CC BY 4.0) re-hosted on Hugging Face, so no account is needed.
Pass --clips to also fetch a few BARD broadcast clips (CC BY 4.0) for trying the pipeline.
"""

import argparse
import json
import re
import shutil
from pathlib import Path

import numpy as np
import yaml
from huggingface_hub import snapshot_download

from tactics.perception.court import LANDMARKS, MIRROR, fit_court

DATA = Path("data/detectors")
# The court labels have 48 slots; these 33 are used and follow the order of LANDMARKS.
SLOTS = [0, 1, 3, 4, 6, 7, 8, 9, 11, 12, 13, 14, 16, 17, 18, 20, 22, 24, 26, 27, 28, 29, 30, 31,
         32, 33, 34, 35, 36, 38, 39, 41, 42]  # fmt: skip
COURT_TEST = ("denver", "cleveland", "los-angeles-lakers")
COURT_VALID = ("boston-celtics-orlando", "indiana-pacers-milwaukee")
PLAYER_TEST = "boston-celtics-orlando"


def prepare_court(raw: Path, out: Path):
    shutil.rmtree(out, ignore_errors=True)
    kept, dropped = {"train": 0, "valid": 0, "test": 0}, 0
    for label in sorted(raw.glob("*/labels/*.txt")):
        game = label.name
        split = "test" if game.startswith(COURT_TEST) else (
            "valid" if game.startswith(COURT_VALID) else "train")
        values = np.array(label.read_text().split("\n")[0].split(), float)
        points = values[5:].reshape(48, 3)[SLOTS]
        seen = points[:, 2] > 0
        if fit_court(points[:, :2] * [1920, 1080], seen.astype(float)) is None:
            dropped += 1
            continue
        for kind in ("images", "labels"):
            (out / split / kind).mkdir(parents=True, exist_ok=True)
        text = " ".join(f"{v:.6g}" for v in [*values[:5], *points.ravel()])
        (out / split / "labels" / label.name).write_text(text + "\n")
        image = label.parent.parent / "images" / f"{label.stem}.jpg"
        shutil.copy(image, out / split / "images")
        kept[split] += 1
    config = {
        "path": str(out.resolve()), "train": "train/images", "val": "valid/images",
        "test": "test/images", "kpt_shape": [len(LANDMARKS), 3], "flip_idx": MIRROR,
        "names": ["court"],
    }  # fmt: skip
    (out / "data.yaml").write_text(yaml.safe_dump(config))
    print("court images:", kept, "| corrupt labels dropped:", dropped)


def prepare_players(raw: Path, out: Path):
    """Hold out one whole game for testing; validate on a time slice of the training games."""
    shutil.rmtree(out, ignore_errors=True)
    splits = {s: {"images": [], "annotations": []} for s in ("train", "valid", "test")}
    categories = None
    for source in ("train", "valid", "test"):
        coco = json.loads((raw / source / "_annotations.coco.json").read_text())
        categories = categories or coco["categories"]
        assert categories == coco["categories"]
        boxes = {}
        for box in coco["annotations"]:
            boxes.setdefault(box["image_id"], []).append(box)
        for image in coco["images"]:
            name = image["file_name"]
            clip = re.match(r".*?-(q\d-\d+_\d+)", name)
            if name.startswith(PLAYER_TEST):
                split = "test"
            else:
                # Whole clips go to one side, so near-identical frames are not shared.
                split = "valid" if clip and sum(map(ord, clip[1])) % 6 == 0 else "train"
            target = splits[split]
            new_id = len(target["images"])
            target["images"].append({**image, "id": new_id})
            for box in boxes.get(image["id"], []):
                target["annotations"].append(
                    {**box, "image_id": new_id, "id": len(target["annotations"])}
                )
            (out / split).mkdir(parents=True, exist_ok=True)
            shutil.copy(raw / source / name, out / split)
    for split, coco in splits.items():
        coco["categories"] = categories
        (out / split / "_annotations.coco.json").write_text(json.dumps(coco))
    print("player images:", {s: len(c["images"]) for s, c in splits.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clips", action="store_true")
    args = parser.parse_args()
    for name, repo in [
        ("court", "koppolusameer/basketball-keypoint-detection-yolov8"),
        ("players", "koppolusameer/basketball-coco-20260416"),
    ]:
        snapshot_download(repo, repo_type="dataset", local_dir=DATA / "raw" / name)
    prepare_court(DATA / "raw/court", DATA / "court")
    prepare_players(DATA / "raw/players", DATA / "players")
    if args.clips:
        patterns = [f"*/{i}.mp4" for i in (20, 60, 100, 140)]
        snapshot_download(
            "GabrieleGiudici/BARD", repo_type="dataset", local_dir="data/bard",
            allow_patterns=patterns,
        )


if __name__ == "__main__":
    main()
