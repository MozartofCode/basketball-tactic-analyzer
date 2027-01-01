"""Score the app's plays in the test videos against the AI-made labels in docs/ai_labels.json.

With `--model models/other.pt` the plays are recomputed from the saved tracks with that model, and
nothing in the app changes.
"""

import argparse
import json
from pathlib import Path

from tactics.api.db import Store
from tactics.plays.accuracy import review, rows, summary
from tactics.plays.model import PlayModel
from tactics.plays.playbook import playbook
from tactics.tracking.schema import CourtTracks


def show(title: str, reviews: list[list[dict]]) -> None:
    result = summary(reviews)
    print(f"\n{title}: {result['videos']} videos, {result['plays']} plays")
    print(f"  plays found {result['recall']:.0%}, likely range {result['recall_range']}")
    print(f"  reports right {result['precision']:.0%}, likely range {result['precision_range']}")
    for row in result["table"]:
        print("  {play:16} found {found:2}  missed {missed:2}  false {false:2}  F1 {f1}".format(**row))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path)
    args = parser.parse_args()
    model = PlayModel(args.model) if args.model else None

    def plays(game: str) -> list[dict]:
        if model is None:
            return store.game(game)["plays"]
        return playbook(CourtTracks.load(store.folder(game) / "tracks.npz"), model)

    labels = json.loads(Path("docs/ai_labels.json").read_text())
    first = {name: rows(plays) for name, plays in labels["first"].items()}
    store = Store(Path("data/games"))
    found = {g["name"]: plays(g["id"])
             for g in store.games(test=True) if g["status"] == "done"}  # fmt: skip
    if missing := first.keys() - found.keys():
        raise SystemExit(f"Not analyzed yet: {', '.join(sorted(missing))}")
    show("App against the labels", [review(found[name], first[name]) for name in first])
    second = {name: [r for r in rows(plays) if not r["unsure"]]
              for name, plays in labels["second"].items()}  # fmt: skip
    show("Second reviewer against the first", [review(second[n], first[n]) for n in second])


if __name__ == "__main__":
    main()
