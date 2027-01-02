# Hoop Lens

[![CI](https://github.com/MozartofCode/hoop-lens/actions/workflows/ci.yml/badge.svg)](https://github.com/MozartofCode/hoop-lens/actions/workflows/ci.yml)

Upload basketball broadcast footage. Get the plays each team ran, with a highlighted clip of each.

![Demo: a video is added, analyzed, and its plays are watched one by one](docs/demo.gif)

[Watch the demo as a video](docs/demo.mp4). It shows the real app analyzing a real NBA clip.
Broadcast footage can't be published here, so the pictures inside the clips are redrawn from the
player and court positions the app found. In the app you see the original footage.

It recognizes five plays: pick and roll, handoff, isolation, post-up and off-ball screen.

**How good is it?** On 20 unseen NBA games it found about a third of the plays (19 of 54), and 70%
of the plays it reported were right (19 of 27). The answers it was compared with were
[labeled by AI, not by a person](#real-broadcasts). A person then checked 11 of those games: it found
12 of 33 plays (36%), and 55% of its reports were right (12 of 22). Treat it as a working prototype.

## Use it

1. Install the tools once: `brew install uv node ffmpeg`
2. Double-click `start.command`, or run `./start.command`. The first start downloads the trained
   models (about 135 MB), then the app opens in your browser.
3. Choose a video, wait, and click a play to watch it. Your videos are listed under Analyze a
   video for 24 hours; name the two teams there so the other pages can count their plays.
4. Press Share on a play for an animated drawing of it, without the footage, to send as a
   link or download as a video. Under the plays, a short summary counts what each team ran.
5. Open the coach report from that summary: play mix, where plays start, a guess at how each
   pick and roll was defended, your own notes, and a report to print or
   download.
6. Optional: `uv run python scripts/add_example_videos.py` adds five example clips for every NBA
   team (from the BARD dataset, CC BY 4.0). Browse them under Teams.

- **Ask the Game** answers typed questions such as "Which team runs the most pick and rolls?" with a
  count and the clips behind it. It is free and stays on your computer: the question is read with
  word patterns, not by a language model. It understands plays, teams, one video ("Knicks at
  Heat"), sides of the court, ways of defending, comparisons ("Celtics vs Knicks"), shares ("how
  often"), the clearest or longest examples, and small spelling slips.
- **Coverages** reads how each play was defended from the ten players' paths: man to man or zone,
  and for pick and rolls switch or stay (no switch). The same reads appear as a tag on each clip and as
  How They Defend on every team page. The limits are set by hand and no coach has checked them.
  On 12 games of NBA position data, where the defense is almost always man to man, it calls 1% of
  plays a zone and leaves 20% unclear. On the example broadcasts it leaves about 40% of plays and
  two thirds of pick and rolls unclear.

The trained models are published with the project's
[releases](https://github.com/MozartofCode/hoop-lens/releases) and are fetched on the
first start; `uv run python scripts/download_models.py` fetches them by hand, or you can
[train your own](#train-the-models). Use videos you have the right to use, filmed from the main sideline camera, up to 15 minutes.
A 10-minute video takes just under 2 minutes on an Apple M5 Pro when nothing else is using the
graphics chip, and about 3 minutes when something is. Everything stays on your computer.

## Put it online

The repository can go on [Vercel](https://vercel.com) as it is, on the free plan:

1. Import the repository as a new project and deploy it. Vercel finds `Dockerfile.vercel`, which
   builds the site, downloads the models and packs the example clips in `library/`.
2. To let visitors add videos, open the project's Storage tab, create a Blob store with **private**
   access, connect it to the project and deploy again. Without it, everything else works.

The public website shows the same pages with these differences: nobody can change the example
videos, a visitor's own video is only on its own page, and it can be up to 60 seconds and 150 MB.
The free plan has one slow processor and no graphics chip, and stops every request after five
minutes, so the analysis runs in rounds of three minutes that save what they saw
(`src/tactics/api/online.py`). In a container with the same limits, one second of video took about
16 seconds. Without a graphics chip the numbers round a little differently, so a few plays differ from
the same video on a Mac. On the 11 games a person checked, it found 11 of 33 plays and 11 of its 17
reports were right (on a Mac: 12 of 33, and 12 of 22). The website stops taking videos at about 10 minutes of film a month, before the plan's
free processor time runs out.

After adding example videos or checking test videos on your own computer, run
`uv run python scripts/build_library.py` and commit `library/` to show them online.

To try the same thing on your computer, without uploads:
`docker build -f Dockerfile.vercel -t hoop-lens . && docker run -p 8080:80 hoop-lens`

## How it works

The app turns video into a top-down map of player movement, then recognizes plays from the movement.
A pick and roll looks the same on the map whatever the arena, jerseys or camera, so the play model
can learn from NBA position data instead of thousands of hand-labelled videos.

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
8. Read the defense and answer questions from the stored plays (`plays/defense.py`, `api/ask.py`).
9. Serve it: FastAPI and SQLite, one background process that analyzes videos in turn, and a React
   page (`api/`, `web/`).

## Results

### Real broadcasts

20 games that were not used to build or tune the app, about 40 seconds each:

| Play | Real plays | Found | Wrongly reported | F1 |
|---|---|---|---|---|
| Pick and roll | 28 | 10 | 1 | 0.51 |
| Handoff | 8 | 2 | 2 | 0.33 |
| Isolation | 8 | 3 | 2 | 0.46 |
| Post-up | 0 | 0 | 1 | n/a |
| Off-ball screen | 10 | 4 | 2 | 0.50 |
| All | 54 | 19 (35%) | 8 | 0.47 |

The likely range is 21% to 51% for plays found and 50% to 91% for reports that were right. The team
was right for every play found.

**Who labeled the plays.** AI reviewers (Claude) did, from still frames at three per second, without
seeing the app's answers. No person has checked them. They marked 32 more plays as unsure, and those
count neither way. A second AI reviewer labeled five of the games separately and matched 10 of the
first one's 11 sure plays. Two copies of the same AI can share the same mistakes, so that agreement
is weaker evidence than two people agreeing.

**Checked by a person.** A person went through 11 of the 20 games on the Accuracy page, answering
yes or no to the app's and the AI reviewers' plays mixed together, and adding any that were missing
([how](#test-it-yourself); the labels are in `docs/human_labels.json`):

| Play | Real plays | Found | Wrongly reported | F1 |
|---|---|---|---|---|
| Pick and roll | 17 | 5 | 1 | 0.43 |
| Handoff | 3 | 1 | 1 | 0.40 |
| Isolation | 2 | 0 | 2 | 0.00 |
| Post-up | 0 | 0 | 1 | n/a |
| Off-ball screen | 11 | 6 | 5 | 0.55 |
| All | 33 | 12 (36%) | 10 | 0.44 |

The likely range is 13% to 57% for plays found and 22% to 83% for reports that were right. The team
was right for every play found. The share of plays found agrees with the AI labels. The share of
reports that were right is lower (55% against 70%), mostly because the person rejected five of the
app's off-ball screens.

**Why it misses plays.** In half of these games, which were checked for causes, the players were
mostly tracked well, but the play model often gave real plays a low score. Accepting lower scores
found a few more plays, but soon added more wrong ones than right ones. The likely fix is training on labeled broadcast
video as well as position data.

**What was tried without labels.** The training data is NBA position data, damaged to look like
broadcast tracking. Measured against 40 other broadcast games, that damage was wrong in places: too
much shaking, almost no sudden jumps, and possessions that were too long. A model trained on 500
games with more realistic damage did better on held-out position data damaged the same way (average
F1 0.62 against 0.59), but not on the 20 real games above:

| Model | Found | Wrongly reported | F1 |
|---|---|---|---|
| Current, at the time | 19 of 54 (35%) | 12 | 0.45 |
| More realistic damage | 15 of 54 (28%) | 7 | 0.39 |

With so few plays, a gap this small could be chance. There is no sign of an improvement, so the app
keeps the current model and the change was dropped.

### Play model on NBA position data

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

On 190 frames from games not used in training, the typical position error is 0.99 ft, and 90% of
mapped frames are under 1.64 ft. No court was found in 1 frame. A larger court model was used at
first: it missed the court in 12 frames, and replacing it cut the wrong play reports above from
12 to 8.

### Player and ball detection

On 132 frames from one game not used in training, it finds 94% of players with 0.30 false boxes per
frame; 0% of frames have fewer than 8 in 10 players found. The ball is found in 64% of the frames
where it is visible. One test game is a small sample.

## Test it yourself

The Accuracy page compares the app with a person watching the same videos:

1. For each video, answer yes, no or not sure to the plays suggested for it. Each one repeats in a
   loop, and you can correct the kind of play or the team before saying yes. The suggestions are
   the app's plays and the AI reviewers' (`docs/ai_labels.json`) mixed in the order they happen,
   and a play both saw is asked once, so nothing says where a suggestion came from.
2. Watch the video through once and mark any play nobody suggested.
3. Finish the video. Its labels can no longer be changed, and the app's plays appear next to yours.
4. The page adds up all finished videos: how many real plays were found, how many reported plays
   were right, whether the team was right, and an F1 score for each play.

Confirming suggestions is quicker than marking everything, and weaker: a suggestion can sway the
answer, and a play that neither the app nor the AI reviewers saw is only counted if the person
adds it, so "plays found" can look a little better than it is. Each video still offers "Mark the
plays yourself instead", with no suggestions and the app's answers hidden.

A reported play counts as right when the kind of play matches and the times overlap by at least
half, the same rule as in the tests below. Plays you mark as "not sure" count neither way. With
five or more videos it also shows a likely range, found by resampling whole videos.

The labels behind the result above are in `docs/ai_labels.json`. To repeat it, download the clips with
`uv run python scripts/download_datasets.py --clips`, start the app, add the games with
`uv run python scripts/add_test_videos.py`, and when they are analyzed run
`uv run python scripts/score_ai_labels.py`.

## Train the models

Only needed to change the models: the app downloads the published ones by itself.

Needs no accounts or API keys. Everything ran on an Apple M5 Pro with 24 GB of memory.

```bash
uv sync
uv run python scripts/download_datasets.py            # detector images
uv run python scripts/train_detectors.py court
uv run python scripts/train_detectors.py players
uv run python scripts/prepare_tracking.py             # NBA position data, several GB
uv run python -m tactics.plays.train --games 250 --epochs 8
```

To adapt the play model to real broadcasts:

1. Run `scripts/prepare_broadcast.py`, then `scripts/add_training_videos.py`.
2. Open `http://localhost:8000/#/training` in the app and label at least 10 games.
3. Run `python -m tactics.plays.finetune`. It keeps a new model only if it does better on games it
   did not train on, and saves the labels it used in `docs/train_labels.json`.

Those training games have no labels yet. As a first try, the same step was run on the 11 test games
a person checked (`python -m tactics.plays.finetune --checked`), training on some and scoring on the
rest, five ways:

| Model, on games it did not train on | Found | Wrongly reported | F1 |
|---|---|---|---|
| Current | 12 of 33 | 10 | 0.44 |
| Adapted, 200 steps | 21 of 33 | 20 | 0.57 |
| Adapted, 400 steps | 18 of 33 | 21 | 0.50 |
| Adapted, 1000 steps | 13 of 33 | 25 | 0.37 |

The best one found many more plays and reported twice as many wrong ones. On the 9 test games it
never saw, scored against the AI labels, it was no better than the current model: 11 of 25 found
with 6 wrong (F1 0.52), against 10 of 25 with 1 wrong (F1 0.56). With 33 plays that is not
evidence of an improvement, so **the app keeps the current model**, and the 11 games still count as
a fair test of it. Longer training did worse, which points to too few labeled games rather than
too little training.

## For developers

- `uv run pytest` runs the tests.
- `npm --prefix web run dev` runs the pages with live reload, next to the running app.
- `uv run python scripts/analyze_clip.py my_clip.mp4` analyzes a video without the app.
- `scripts/evaluate_detectors.py court|players` scores the detectors, `scripts/benchmark.py`
  measures speed and `scripts/make_demo.py` records the demo.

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

AGPL-3.0-or-later, because the court model uses Ultralytics YOLO. Footage and datasets are not
included. The trained models are published with the releases, not in the repository; the play
model was trained on the NBA movement logs above, so treat it as non-commercial too.

## Privacy and terms

The app has no accounts, cookies or tracking. Uploaded videos are deleted after 24 hours. The
Privacy, Terms and Credits pages are linked at the bottom of every page (`web/src/Legal.tsx`).
Hoop Lens is not affiliated with the NBA or any team.
