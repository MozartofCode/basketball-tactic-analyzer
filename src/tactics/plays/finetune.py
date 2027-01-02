"""Adapt the play model to real broadcasts: `python -m tactics.plays.finetune`.

Starts from the model trained on NBA position data and continues on a mix of that data and labeled
broadcast games. Every setting is judged on games the model did not train on (five folds). Labels
made on the app's training page are copied to docs/train_labels.json first, so the result can be
repeated without the app. The new model is saved only if it beats the old one on those unseen
games.

With `--checked` the games are the test videos a person has finished on the Accuracy page instead
(copied to docs/human_labels.json). A model saved this way has trained on those videos, so they
can no longer test it: only the five-fold score above and the test videos left unfinished can.
"""

import argparse
import json
import shutil
import time
from pathlib import Path

import numpy as np
import torch

from tactics.api.db import Store
from tactics.perception.detect import device as best_device
from tactics.plays.accuracy import MIN_GAMES, rows
from tactics.plays.dataset import active, features, mirrored, split_of, windows
from tactics.plays.evaluate import match, scores
from tactics.plays.events import STEP, decode
from tactics.plays.model import PlayTransformer, predict
from tactics.plays.possessions import split_possessions
from tactics.plays.rules import PLAYS, Event
from tactics.plays.train import GAMES, load_training
from tactics.tracking.schema import CourtTracks

BROADCAST, LABELS = Path("data/broadcast"), Path("docs/train_labels.json")
CHECKED = Path("docs/human_labels.json")
FOLDS, VIDEO, REPLAY = 5, 128, 384  # folds, then windows of each kind in a batch
SETTINGS = [(200, 1e-4), (400, 3e-4), (1000, 3e-4), (1000, 1e-3)]  # steps, learning rate
GRID = np.arange(0.1, 0.96, 0.05)


class Game:
    """One labeled broadcast game: its possessions and the plays seen in it."""

    def __init__(self, name: str, labels: list[dict], tracks: Path | None = None):
        self.possessions = split_possessions(
            CourtTracks.load(tracks or BROADCAST / name / "tracks.npz"), video=True
        )
        events = [(Event(r["play"], r["start"], r["end"]), r["unsure"]) for r in rows(labels)]
        self.sure = [e for e, unsure in events if not unsure]
        self.unsure = [e for e, unsure in events if unsure]
        self.cases = [windows(p, STEP) for p in self.possessions]

    def training(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        parts = []
        for possession in self.possessions:
            xy, handler, times = windows(possession, 1)
            times = times + possession.start
            y = np.zeros((len(times), len(PLAYS)), np.int8)
            for event in self.sure + self.unsure:
                y[active(event, times, 0.5), PLAYS.index(event.play)] = -1
            for event in self.sure:
                y[active(event, times), PLAYS.index(event.play)] = 1
            parts.append((xy, handler, y))
        return tuple(np.concatenate(p) for p in zip(*parts, strict=True))

    def predict(self, net, device) -> list[np.ndarray]:
        return [predict(net, xy, handler, device) for xy, handler, _ in self.cases]

    def count(self, guesses: list[np.ndarray], thresholds) -> np.ndarray:
        """(plays, [found, false, missed]) over the whole game."""
        found = []
        for possession, guess, (_, _, times) in zip(
            self.possessions, guesses, self.cases, strict=True
        ):
            for e in decode(guess, times, possession.seconds, thresholds):
                start = possession.start
                found.append(Event(e.play, start + e.start, start + e.end, confidence=e.confidence))
        return match(found, self.sure, self.unsure)


def load_base(path: Path, device: str) -> tuple[PlayTransformer, np.ndarray]:
    saved = torch.load(path, map_location=device, weights_only=True)
    net = PlayTransformer().to(device)
    net.load_state_dict(saved["weights"])
    return net.eval(), np.array(saved["thresholds"])


def adapt(base: Path, video, replay, steps: int, rate: float, device: str) -> PlayTransformer:
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    net, _ = load_base(base, device)
    net.train()
    optimizer = torch.optim.AdamW(net.parameters(), lr=rate, weight_decay=0.05)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, rate, total_steps=steps)
    # Show windows with a play as often as windows without one.
    plays = (video[2] == 1).any(axis=1)
    odds = np.where(plays, 0.5 / max(plays.sum(), 1), 0.5 / max((~plays).sum(), 1))
    for _ in range(steps):
        a = rng.choice(len(odds), VIDEO, p=odds / odds.sum())
        b = rng.integers(0, len(replay[0]), REPLAY)
        real = video[0][a] + rng.normal(0, 0.5, (VIDEO, 1, 10, 2)).astype(np.float32)
        flip = rng.random(VIDEO) < 0.5
        real[flip] = mirrored(real[flip])
        hidden = np.argwhere(rng.random((VIDEO, 10)) < 0.05)
        real[hidden[:, 0], :, hidden[:, 1]] = np.nan
        xy = np.concatenate([real, replay[0][b].astype(np.float32)])
        x = features(xy, np.concatenate([video[1][a], replay[1][b]]))
        target = torch.from_numpy(np.concatenate([video[2][a], replay[2][b]]).astype(np.float32))
        target = target.to(device)
        loss = torch.nn.functional.binary_cross_entropy_with_logits(
            net(torch.from_numpy(x).to(device)), target.clamp(min=0), reduction="none"
        ) * (target >= 0)
        loss = loss[:VIDEO].mean() + loss[VIDEO:].mean()
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        optimizer.step()
        schedule.step()
    return net.eval()


def tune(games: list[Game], guesses) -> np.ndarray:
    """The threshold per play with the best F1. Ties go to the middle of the best range."""
    best = []
    tables = np.array([
        scores(sum(g.count(s, np.full(len(PLAYS), t)) for g, s in zip(games, guesses, strict=True)))
        for t in GRID
    ])  # fmt: skip
    for k in range(len(PLAYS)):
        f1 = tables[:, k, 2]
        smooth = np.convolve(np.pad(f1, 1, mode="edge"), np.ones(3) / 3, "valid")
        best.append(float(np.median(GRID[smooth >= smooth.max() - 1e-9])))
    return np.array(best)


def total(games, guesses, thresholds) -> np.ndarray:
    return sum(g.count(s, thresholds) for g, s in zip(games, guesses, strict=True))


def tuned_elsewhere(games, guesses, folds) -> np.ndarray:
    """Counts where each fold uses thresholds tuned on the other folds."""
    out = 0
    for fold in range(FOLDS):
        inside = [i for i in range(len(games)) if folds[i] == fold]
        others = [i for i in range(len(games)) if folds[i] != fold]
        thresholds = tune([games[i] for i in others], [guesses[i] for i in others])
        out = out + total([games[i] for i in inside], [guesses[i] for i in inside], thresholds)
    return out


def describe(name: str, counts: np.ndarray) -> float:
    found, false, missed = counts.sum(axis=0)
    f1 = 2 * found / max(2 * found + false + missed, 1)
    each = " ".join(f"{v:.2f}" for v in scores(counts)[:, 2])
    print(f"{name:34} found {found:3}  false {false:3}  missed {missed:3}  F1 {f1:.3f}  [{each}]",
          flush=True)  # fmt: skip
    return f1


def load_labels(store: Store) -> dict[str, list[dict]]:
    if labels := store.training_labels():
        LABELS.write_text(json.dumps(labels, indent=1) + "\n")
    return json.loads(LABELS.read_text()) if LABELS.exists() else {}


def load_checked(store: Store) -> tuple[dict[str, list[dict]], dict[str, Path]]:
    """The plays a person confirmed in finished test videos, and where each video's tracks are."""
    kept, labels, tracks = ("play", "team", "start", "end", "unsure"), {}, {}
    for game in store.games(test=True):
        if game["labeled"] and game["status"] == "done":
            found = store.game(game["id"])["labels"]
            labels[game["name"]] = [{k: r[k] for k in kept} | {"unsure": bool(r["unsure"])} for r in found]
            tracks[game["name"]] = store.folder(game["id"]) / "tracks.npz"
    if labels:
        CHECKED.write_text(json.dumps(dict(sorted(labels.items())), indent=1) + "\n")
    return labels, tracks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path("models/plays_positions.pt"))
    parser.add_argument("--out", type=Path, default=Path("models/plays.pt"))
    parser.add_argument("--replay-games", type=int, default=60)
    parser.add_argument("--checked", action="store_true",
                        help="learn from the test videos finished on the Accuracy page")  # fmt: skip
    args = parser.parse_args()
    device = best_device()
    store, tracks = Store(Path("data/games")), {}
    labels, tracks = load_checked(store) if args.checked else (load_labels(store), {})
    if len(labels) < MIN_GAMES:
        raise SystemExit(f"Finish at least {MIN_GAMES} games on the "
                         f"{'Accuracy' if args.checked else 'training'} page first. "
                         f"{len(labels)} are finished.")  # fmt: skip
    if not args.base.exists():
        shutil.copy("models/plays.pt", args.base)
    games = [Game(name, plays, tracks.get(name)) for name, plays in sorted(labels.items())]
    print(f"{len(games)} games, {sum(len(g.possessions) for g in games)} possessions, "
          f"{sum(len(g.sure) for g in games)} sure plays, {sum(len(g.unsure) for g in games)} unsure")  # fmt: skip
    paths = [p for p in sorted(GAMES.glob("*.npz")) if split_of(p) == "train"]
    chosen = [paths[int(i)] for i in np.linspace(0, len(paths) - 1, args.replay_games)]
    replay = load_training(chosen, seed=1)
    video = [g.training() for g in games]
    folds = np.random.default_rng(0).permutation(len(games)) % FOLDS

    def gather(keep):
        return tuple(np.concatenate(p) for p in zip(*[video[i] for i in keep], strict=True))

    base, thresholds = load_base(args.base, device)
    guesses = [g.predict(base, device) for g in games]
    before = describe("before", total(games, guesses, thresholds))
    describe("before, new thresholds", tuned_elsewhere(games, guesses, folds))
    best = (before,)
    for steps, rate in SETTINGS:
        begin = time.time()
        guesses = [None] * len(games)
        for fold in range(FOLDS):
            net = adapt(args.base, gather(np.flatnonzero(folds != fold)), replay, steps, rate, device)
            for i in np.flatnonzero(folds == fold):
                guesses[i] = games[i].predict(net, device)
        f1 = describe(f"{steps} steps at {rate:g} ({time.time() - begin:.0f}s)",
                      tuned_elsewhere(games, guesses, folds))  # fmt: skip
        if f1 > best[0]:
            best = (f1, steps, rate, tune(games, guesses))
    if len(best) == 1:
        print("No setting beat the current model, so nothing was saved")
        return
    _, steps, rate, thresholds = best
    net = adapt(args.base, gather(range(len(games))), replay, steps, rate, device)
    torch.save({"weights": net.state_dict(), "thresholds": thresholds.tolist()}, args.out)
    print(f"saved {args.out}: {steps} steps at {rate:g}, thresholds {thresholds.round(2)}")


if __name__ == "__main__":
    main()
