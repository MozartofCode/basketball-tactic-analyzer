"""The app's plays against the plays a person marked in the same videos."""

import numpy as np

from tactics.plays.evaluate import on_ambiguous, pair, scores
from tactics.plays.rules import PLAYS, Event

RESAMPLES = 2000
MIN_GAMES = 10  # labeled broadcast games needed before retraining makes sense


def rows(labels: list[dict]) -> list[dict]:
    """A play marked at one moment runs from a second before it to two seconds after."""
    return [
        {"start": max(0, r["moment"] - 1), "end": r["moment"] + 2, **r} if "moment" in r else r
        for r in labels
    ]


def review(found: list[dict], labels: list[dict]) -> list[dict]:
    """Every marked or reported play with a verdict: found, missed, false or unsure."""

    def events(rows):
        return [Event(r["play"], r["start"], r["end"], confidence=r.get("confidence", 1.0))
                for r in rows]  # fmt: skip

    sure = [r for r in labels if not r["unsure"]]
    doubtful = events([r for r in labels if r["unsure"]])
    out = []
    for play in PLAYS:
        reported, real = ([r for r in rows if r["play"] == play] for rows in (found, sure))
        reported_events, real_events = events(reported), events(real)
        row_of = {id(e): r for e, r in
                  zip(reported_events + real_events, reported + real, strict=True)}  # fmt: skip
        hits = set()
        for event, hit in pair(reported_events, real_events):
            row = _row(row_of[id(event)])
            if hit is not None:
                hits.add(id(hit))
                label = row_of[id(hit)]
                row = _row(label) | {"verdict": "found", "team_right": label["team"] == row["team"]}
            else:
                row["verdict"] = "unsure" if on_ambiguous(event, doubtful) else "false"
            out.append(row)
        out += [_row(row_of[id(e)]) | {"verdict": "missed"} for e in real_events
                if id(e) not in hits]  # fmt: skip
    return sorted(out, key=lambda r: r["start"])


def _row(source: dict) -> dict:
    return {k: source[k] for k in ("play", "team", "start", "end")}


def summary(reviews: list[list[dict]]) -> dict:
    """Totals over videos. Ranges come from resampling whole videos, not single plays."""
    counts = np.zeros((len(reviews), len(PLAYS), 3), int)  # found, false, missed
    for i, rows in enumerate(reviews):
        for row in rows:
            if row["verdict"] != "unsure":
                kind = ("found", "false", "missed").index(row["verdict"])
                counts[i, PLAYS.index(row["play"]), kind] += 1
    total = counts.sum(axis=0)
    table = scores(total)
    found = [r for rows in reviews for r in rows if r["verdict"] == "found"]
    rng = np.random.default_rng(0)
    picks = rng.integers(0, len(reviews), (RESAMPLES, len(reviews)))
    hit, false, missed = counts.sum(axis=1)[picks].sum(axis=1).T

    def share(part, whole):
        part, whole = np.asarray(part, float), np.asarray(whole)
        return np.divide(part, whole, out=np.full(part.shape, np.nan), where=whole > 0)

    def spread(values):
        values = values[np.isfinite(values)]
        if len(reviews) < 5 or len(values) == 0:
            return None  # too few videos to say anything about the range
        return np.percentile(values, [2.5, 97.5]).round(3).tolist()

    def one(part, whole):
        return round(float(part / whole), 3) if whole else None

    a, b, c = (int(v) for v in total.sum(axis=0))
    present = total[:, 0] + total[:, 2] > 0
    return {
        "videos": len(reviews),
        "plays": a + c,
        "recall": one(a, a + c),
        "recall_range": spread(share(hit, hit + missed)),
        "precision": one(a, a + b),
        "precision_range": spread(share(hit, hit + false)),
        "average_f1": round(float(table[:, 2].mean()), 3) if present.all() else None,
        "team_right": one(sum(r["team_right"] for r in found), len(found)),
        "table": [
            {"play": play, "found": int(n[0]), "false": int(n[1]), "missed": int(n[2]),
             "f1": round(float(row[2]), 2) if n.sum() else None}
            for play, n, row in zip(PLAYS, total, table, strict=True)
        ],
    }  # fmt: skip
