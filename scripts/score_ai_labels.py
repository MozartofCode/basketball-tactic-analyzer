"""Score the app's plays in the test videos against the AI-made labels in docs/ai_labels.json."""

import json
from pathlib import Path

from tactics.api.db import Store
from tactics.plays.accuracy import review, summary


def rows(labels: list[dict]) -> list[dict]:
    """A play marked at one moment runs from a second before it to two seconds after."""
    return [
        {"start": max(0, r["moment"] - 1), "end": r["moment"] + 2, **r} if "moment" in r else r
        for r in labels
    ]


def show(title: str, reviews: list[list[dict]]) -> None:
    result = summary(reviews)
    print(f"\n{title}: {result['videos']} videos, {result['plays']} plays")
    print(f"  plays found {result['recall']:.0%}, likely range {result['recall_range']}")
    print(f"  reports right {result['precision']:.0%}, likely range {result['precision_range']}")
    for row in result["table"]:
        print("  {play:16} found {found:2}  missed {missed:2}  false {false:2}  F1 {f1}".format(**row))


def main() -> None:
    labels = json.loads(Path("docs/ai_labels.json").read_text())
    first = {name: rows(plays) for name, plays in labels["first"].items()}
    store = Store(Path("data/games"))
    found = {g["name"]: store.game(g["id"])["plays"]
             for g in store.games(test=True) if g["status"] == "done"}  # fmt: skip
    if missing := first.keys() - found.keys():
        raise SystemExit(f"Not analyzed yet: {', '.join(sorted(missing))}")
    show("App against the labels", [review(found[name], first[name]) for name in first])
    second = {name: [r for r in rows(plays) if not r["unsure"]]
              for name, plays in labels["second"].items()}  # fmt: skip
    show("Second reviewer against the first", [review(second[n], first[n]) for n in second])


if __name__ == "__main__":
    main()
