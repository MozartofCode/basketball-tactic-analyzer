"""Track the players in every BARD game outside the test set, to train the play model on real video.

Writes data/broadcast/<game>/video.mp4 and tracks.npz. Games already done are skipped.
"""

import json
from pathlib import Path

from add_test_videos import CLIPS, stitch, title

from tactics.api.worker import load_models
from tactics.perception.pipeline import analyze

OUT = Path("data/broadcast")


def main():
    test = json.loads(Path("docs/ai_labels.json").read_text())["first"]
    folders = [f for f in sorted(CLIPS.glob("*-vs-*")) if title(f) not in test]
    for folder in folders:
        video = OUT / folder.name / "video.mp4"
        if not video.exists():
            video.parent.mkdir(parents=True, exist_ok=True)
            part = video.with_name("part.mp4")
            stitch(folder, part)
            part.rename(video)
    objects, court, _ = load_models()
    for number, folder in enumerate(folders, 1):
        target = OUT / folder.name / "tracks.npz"
        if not target.exists():
            analyze(OUT / folder.name / "video.mp4", objects, court).tracks.save(target)
        print(f"{number}/{len(folders)} {folder.name}", flush=True)


if __name__ == "__main__":
    main()
