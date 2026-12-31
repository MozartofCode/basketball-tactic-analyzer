"""Train the play model and compare it with both baselines: `python -m tactics.plays.train`."""

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

import numpy as np
import torch

from tactics.perception.detect import device as best_device
from tactics.plays.baseline import Boosting
from tactics.plays.dataset import features, game_windows, split_of
from tactics.plays.evaluate import Benchmark, report, scores
from tactics.plays.model import PlayTransformer, predict
from tactics.plays.rules import PLAYS

GAMES = Path("data/sportvu/games")


def load_training(games: list[Path], seed: int):
    with ProcessPoolExecutor(4) as pool:
        parts = list(pool.map(partial(game_windows, seed=seed, copies=1), games, chunksize=4))
    return tuple(np.concatenate(p) for p in zip(*parts, strict=True))


def train(xy, handler, y, valid: Benchmark, epochs: int, batch: int = 512):
    device = best_device()
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    net = PlayTransformer().to(device)
    steps = epochs * (len(xy) // batch)
    optimizer = torch.optim.AdamW(net.parameters(), lr=2e-3, weight_decay=0.02)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, 2e-3, total_steps=steps, pct_start=0.1)
    best, weights = -1.0, None
    for epoch in range(epochs):
        begin, total = time.time(), 0.0
        net.train()
        order = rng.permutation(len(xy))[: len(xy) // batch * batch].reshape(-1, batch)
        for chosen in order:
            x = features(xy[chosen].astype(np.float32), handler[chosen])
            target = torch.from_numpy(y[chosen].astype(np.float32)).to(device)
            loss = torch.nn.functional.binary_cross_entropy_with_logits(
                net(torch.from_numpy(x).to(device)), target.clamp(min=0),
                weight=(target >= 0).float(),
            )
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            optimizer.step()
            schedule.step()
            total += loss.detach()
        net.eval()
        guesses = valid.predict(lambda a, b: predict(net, a, b, device))
        thresholds = valid.tune(guesses)
        f1 = scores(valid.score(guesses, thresholds))[:, 2]
        print(f"epoch {epoch + 1}: loss {float(total) / len(order):.4f}  valid F1 {f1.round(2)}  "
              f"mean {f1.mean():.3f}  ({time.time() - begin:.0f}s)", flush=True)  # fmt: skip
        if f1.mean() > best:
            best = f1.mean()
            weights = {k: v.cpu().clone() for k, v in net.state_dict().items()}
            chosen_thresholds = thresholds
    net.load_state_dict(weights)
    return net.eval(), chosen_thresholds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=int, default=250, help="training games to use")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--out", type=Path, default=Path("models/plays.pt"))
    args = parser.parse_args()
    games = {"train": [], "valid": [], "test": []}
    for path in sorted(GAMES.glob("*.npz")):
        games[split_of(path)].append(path)
    # The files are named by date, so take an even spread across the season.
    picks = np.linspace(0, len(games["train"]) - 1, min(args.games, len(games["train"])))
    chosen = [games["train"][int(i)] for i in picks]
    begin = time.time()
    xy, handler, y = load_training(chosen, seed=0)
    print(f"{len(chosen)} games, {len(xy)} windows in {time.time() - begin:.0f}s; positives "
          f"{dict(zip(PLAYS, (y == 1).sum(axis=0).tolist(), strict=True))}", flush=True)  # fmt: skip
    valid = Benchmark(games["valid"][:12], seed=1)
    net, thresholds = train(xy, handler, y, valid, args.epochs)
    args.out.parent.mkdir(exist_ok=True)
    torch.save({"weights": net.state_dict(), "thresholds": thresholds.tolist()}, args.out)

    sample = np.random.default_rng(0).permutation(len(xy))[:150_000]
    boosting = Boosting().fit(xy[sample], handler[sample], y[sample])
    boosting_thresholds = valid.tune(valid.predict(boosting))

    test = Benchmark(games["test"][:25], seed=2)
    device = best_device()
    counts = {
        "rules": test.rules(),
        "boosting": test.score(test.predict(boosting), boosting_thresholds),
        "transformer": test.score(
            test.predict(lambda a, b: predict(net, a, b, device)), thresholds
        ),
    }
    print(f"\ntest: {len(games['test'][:25])} unseen games, {len(test.cases)} possessions")
    for name, value in counts.items():
        print(report(name, value))
    Path("models/plays_results.json").write_text(
        json.dumps({n: scores(c).round(3).tolist() for n, c in counts.items()}, indent=1)
    )


if __name__ == "__main__":
    main()
