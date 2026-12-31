# Basketball Tactic Analyzer

Turns basketball broadcast footage into a playbook: which plays each team ran, with a highlighted
clip of each one.

It converts video into a top-down map of player movement, then recognizes plays from the movement.
A pick and roll looks the same on the map whatever the arena, jerseys or camera, so the play model
can learn from NBA position data instead of thousands of hand-labelled videos.

It recognizes five plays: pick and roll, handoff, isolation, post-up and off-ball screen.

Each play clip shows:

- a box around every player on court, in their team's color
- thick labelled boxes on the players running the play (ball handler, screener, passer, cutter)
- the path those players took, drawn on the floor, and a line linking them
- the play's name and the model's confidence
- a top-down court map

In the web app you upload a video, see each team's plays drawn as X's-and-O's diagrams from the
players' real movement, and click one to watch its clip.

**Status:** the web app runs on your own computer. It includes a page for measuring accuracy on real
broadcasts, but nobody has finished labeling the test videos yet, so there is no result to report.

## How it works

1. Find camera cuts, ignoring flashes and fast pans (`perception/shots.py`, `court.py`).
2. Detect players, ball and 33 court landmarks (`perception/detect.py`).
3. Map the image to court feet. Close-ups and replays without a visible court are dropped
   (`perception/court.py`).
4. Track players, split teams by jersey color, find the ball handler (`perception/track.py`,
   `teams.py`).
5. Cut the movement into half-court possessions (`plays/possessions.py`).
6. Score every 4-second window with a small transformer and merge the scores into plays
   (`plays/model.py`, `events.py`).
7. Work out who ran the play and draw it on the video (`plays/roles.py`, `perception/highlight.py`).
8. Serve it: FastAPI and SQLite, one background process that analyzes videos in turn, and a React
   page (`api/`, `web/`).

## Setup

Needs [uv](https://docs.astral.sh/uv/), ffmpeg and Node.js. No accounts or API keys. Trained weights are not
included, so train them first. Everything ran on an Apple M5 Pro with 24 GB of memory.

```bash
uv sync
uv run python scripts/download_datasets.py            # detector images
uv run python scripts/train_detectors.py court
uv run python scripts/train_detectors.py players
uv run python scripts/prepare_tracking.py             # NBA position data, several GB
uv run python -m tactics.plays.train --games 250 --epochs 8
```

Then build the pages once and start the app:

```bash
npm --prefix web ci
npm --prefix web run build
uv run python -m tactics.api
```

Open http://localhost:8000. It takes MP4, MOV, M4V, MKV and WebM videos up to 15 minutes and 3 GB,
filmed from the main sideline camera, that you have the right to use. A video of
4 minutes 46 seconds took just under 3 minutes on the M5 Pro. Videos and clips stay in `data/games/`
on your computer until you delete them in the app. The app has no login and only accepts
connections from the same computer.

To work on the pages, run `npm --prefix web run dev` next to the server.

Without the app, `uv run python scripts/analyze_clip.py my_clip.mp4` lists the plays and writes the
highlighted clips, the raw results and a side-by-side check video to `outputs/`.

`uv run pytest` runs the tests. `scripts/evaluate_detectors.py court|players` scores the detectors
and `scripts/benchmark.py` measures speed.

## Measuring accuracy on real broadcasts

The Accuracy page compares the app with a person watching the same videos:

1. Mark every play you see, with the keyboard or the mouse. The app's answers stay hidden.
2. Finish the video. Its labels can no longer be changed, and the app's plays appear next to yours.
3. The page adds up all finished videos: how many real plays were found, how many reported plays
   were right, whether the team was right, and an F1 score for each play.

A reported play counts as right when the kind of play matches and the times overlap by at least
half, the same rule as in the tests below. Plays you mark as "not sure" count neither way. With
five or more videos it also shows a likely range, found by resampling whole videos.

`uv run python scripts/download_datasets.py --clips` and then
`uv run python scripts/add_test_videos.py` add games that were not used while building the
pipeline. Add `--games N` for more.

## Results

### Play recognition

F1 score on 25 games (4,403 possessions) that no method saw during training:

| Play | Hand-written rules | Gradient boosting | Transformer |
|---|---|---|---|
| Pick and roll | 0.42 | 0.74 | **0.84** |
| Handoff | 0.65 | 0.66 | **0.75** |
| Isolation | 0.42 | 0.47 | **0.55** |
| Post-up | 0.51 | 0.75 | **0.77** |
| Off-ball screen | 0.60 | 0.52 | **0.63** |
| Average | 0.52 | 0.63 | **0.71** |

**What this does and does not show.** The correct answers come from hand-written rules applied to
clean position data. Each method then sees a copy damaged to imitate broadcast video: jitter,
missing players, a lost ball, swapped identities. So the scores measure how well a method recovers
those rule-based answers from messy input. They are not agreement with a coach, and not accuracy on
real broadcasts.

### Court mapping

On 190 frames from games not used in training, the typical position error is 0.96 ft, and 90% of
mapped frames are under 2.85 ft. No court was found in 11 frames.

### Player and ball detection

On 132 frames from one game not used in training, it finds 94% of players with 0.30 false boxes per
frame; 0% of frames have fewer than 8 in 10 players found. The ball is found in 64% of the frames
where it is visible. One test game is a small sample.

### Real broadcast clips

A spot check, not a benchmark: ten clips of about 10 seconds from different games, reviewed from
still frames by the AI assistant that helped build this, not by a coach. All ten gave a usable
possession, and four gave plays, five in total. Two handoffs and a pick and roll looked right, with
the right players labelled. An off-ball screen had a defender labelled as the cutter, and an
isolation looked wrong. The six clips without a play were not checked for missed ones. Some of
these clips were also used to fix problems in the pipeline.

## Known limits

- In crowds, a box can jump to another player for a moment, so a role label can land on the wrong
  person. Off-ball screens suffer most.
- Isolation is the weakest play: about half of its detections are wrong even in the test above.
- The ball is often hidden, so who has it is partly inferred from how the teams are spaced.
- The player detector learned from only three games, all involving the Celtics.
- Blurry footage costs plays: squeezing one test video to 1.5 Mbps lost two of its three plays.
- Close-ups, replays and unusual camera angles are skipped.

## Data

| Data | Used for | Terms |
|---|---|---|
| [Court landmarks](https://huggingface.co/datasets/koppolusameer/basketball-keypoint-detection-yolov8) | Court model | CC BY 4.0, originally from Roboflow |
| [Players and ball](https://huggingface.co/datasets/koppolusameer/basketball-coco-20260416) | Player model | CC BY 4.0, originally from Roboflow |
| [2015-16 NBA movement logs](https://github.com/sealneaward/nba-movement-data) | Play model | Rights to the underlying NBA data are unclear: non-commercial use, not redistributed |

The published train and test splits mixed frames of the same games, so the scripts split them again
by game.

## License

AGPL-3.0-or-later, because the court model uses Ultralytics YOLO. Footage, datasets and model
weights are not included.
