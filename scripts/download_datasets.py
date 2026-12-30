"""Download the two detector datasets. Needs ROBOFLOW_API_KEY in .env.

Check each dataset's license on its page before training:
  https://universe.roboflow.com/roboflow-jvuqo/basketball-player-detection-3-ycjdo
  https://universe.roboflow.com/roboflow-jvuqo/basketball-court-detection-2
"""

import os
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv
from roboflow import Roboflow

from tactics.perception.court import LANDMARKS

DATA = Path("data/detectors")


def main():
    load_dotenv()
    key = os.environ.get("ROBOFLOW_API_KEY")
    if not key:
        sys.exit("Add your Roboflow key to .env first (copy .env.example to .env).")
    workspace = Roboflow(api_key=key).workspace("roboflow-jvuqo")
    for name, project, fmt, version in [
        ("players", "basketball-player-detection-3-ycjdo", "coco", None),
        ("court", "basketball-court-detection-2", "yolov8", 13),
    ]:
        source = workspace.project(project)
        if version is None:
            version = max(int(v.version) for v in source.versions())
        print(f"{name}: {project} version {version}")
        source.version(version).download(fmt, location=str(DATA / name), overwrite=False)

    config = yaml.safe_load((DATA / "court/data.yaml").read_text())
    count = config["kpt_shape"][0]
    print("court landmarks:", count, "| flip order:", config.get("flip_idx"))
    if count != len(LANDMARKS):
        sys.exit(f"The court template has {len(LANDMARKS)} landmarks but the dataset has {count}.")


if __name__ == "__main__":
    main()
