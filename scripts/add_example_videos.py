"""Put five example videos for every NBA team in the app, from BARD broadcast clips (CC BY 4.0).

BARD has 60 games, so a team with fewer than five games gets more than one video from the same
game, each cut from different clips. Games in the accuracy test use clips the test does not.
The app analyzes the videos like any upload, so keep it running. Safe to run again.
"""

import json
import os
import shutil
from collections import Counter
from pathlib import Path

from add_test_videos import CLIPS, stitch, title
from huggingface_hub import HfApi, hf_hub_download

from tactics.api.db import Store
from tactics.perception.pipeline import video_info

REPO = "GabrieleGiudici/BARD"
BROADCAST = Path("data/broadcast")
PER_TEAM = 5
# Teams the app found no plays of their own for in their first videos get more, so no page is empty.
MORE = {"lal": 4, "uta": 8, "was": 8}
NAMES = {
    "atl": "Hawks", "bkn": "Nets", "bos": "Celtics", "cha": "Hornets", "chi": "Bulls",
    "cle": "Cavaliers", "dal": "Mavericks", "den": "Nuggets", "det": "Pistons", "gsw": "Warriors",
    "hou": "Rockets", "ind": "Pacers", "lac": "Clippers", "lal": "Lakers", "mem": "Grizzlies",
    "mia": "Heat", "mil": "Bucks", "min": "Timberwolves", "nop": "Pelicans", "nyk": "Knicks",
    "okc": "Thunder", "orl": "Magic", "phi": "76ers", "phx": "Suns", "por": "Trail Blazers",
    "sac": "Kings", "sas": "Spurs", "tor": "Raptors", "uta": "Jazz", "was": "Wizards",
}  # fmt: skip


def plan(folders: list[str], tested: set[str]) -> list[tuple[str, int]]:
    """(game folder, part) pairs that give every team at least PER_TEAM videos.

    Part 0 is the clips the accuracy test and the training videos use, so tested games start at 1.
    """
    teams = {f: f.split("-")[0:3:2] for f in folders}
    parts = {f: [1 if f in tested else 0] for f in folders}
    count = Counter(team for pair in teams.values() for team in pair)
    while any(count[t] < PER_TEAM for t in NAMES):
        # The game that helps the most teams still short, then the one used least so far.
        best = max(folders, key=lambda f: (sum(count[t] < PER_TEAM for t in teams[f]),
                                           -len(parts[f]), f))  # fmt: skip
        parts[best].append(parts[best][-1] + 1)
        count.update(teams[best])
    for team, videos in MORE.items():
        for _ in range(videos):
            best = min((f for f in folders if team in teams[f]), key=lambda f: (len(parts[f]), f))
            parts[best].append(parts[best][-1] + 1)
    return [(f, part) for f in folders for part in parts[f]]


def sides(game: dict, first: str | None) -> dict:
    """Which real team is the app's first team, and both teams' names unless someone renamed them.

    docs/example_teams.json was read by eye from the shirts in the analysis these videos have now,
    so a video that is analyzed again has to be checked again.
    """
    if not first or game["status"] != "done":
        return {}
    second = game["home"] if first == game["away"] else game["away"]
    names = {"team_a": NAMES[first]} if game["team_a"] == "Team 1" else {}
    return {"team0": first} | names | ({"team_b": NAMES[second]} if game["team_b"] == "Team 2" else {})


def clips_for(numbers: list[int], part: int) -> list[int]:
    """Four clips spread over a stretch of the game, different for every part."""
    stretch, shift = divmod(part, 4)  # parts 0 to 3 share the first 180 clips, 4 to 7 the next
    return [min((n for n in numbers if n >= start), default=numbers[-1])
            for start in range(20 + 180 * stretch + 10 * shift, 180 * (stretch + 1), 40)]  # fmt: skip


def main():
    store = Store(Path("data/games"))
    available: dict[str, list[int]] = {}
    for file in HfApi().list_repo_files(REPO, repo_type="dataset"):
        folder, _, name = file.partition("/")
        if "-vs-" in folder and name.endswith(".mp4"):
            available.setdefault(folder, []).append(int(name[:-4]))
    tested_titles = set(json.loads(Path("docs/ai_labels.json").read_text())["first"])
    tested = {f for f in available if title(Path(f)) in tested_titles}
    known = {g["name"]: g for g in store.games() if g["example"]}
    shirts = json.loads(Path("docs/example_teams.json").read_text())
    wanted = plan(sorted(available), tested)
    for number, (folder, part) in enumerate(wanted, 1):
        away, _, home = folder.split("-")[:3]
        first = 1 if folder in tested else 0
        name = f"{NAMES[away]} at {NAMES[home]}" + (
            f", set {part - first + 1}" if part > first else ""
        )
        if name in known:
            game = known[name] | {"away": away, "home": home}
            store.update(game["id"], away=away, home=home, **sides(game, shirts.get(name)))
            continue
        game = store.new_id()
        target = store.folder(game) / "source.mp4"
        target.parent.mkdir()
        try:
            ready = BROADCAST / folder / "video.mp4"
            if part == 0 and ready.exists():
                os.link(ready, target)  # the same file, not a second copy
            else:
                pieces = CLIPS / "examples" / f"{folder}-{part}"
                pieces.mkdir(parents=True, exist_ok=True)
                for clip in clips_for(sorted(available[folder]), part):
                    got = hf_hub_download(REPO, f"{folder}/{clip}.mp4", repo_type="dataset",
                                          local_dir=CLIPS)  # fmt: skip
                    link = pieces / f"{clip}.mp4"
                    if not link.exists():
                        os.link(got, link)
                stitch(pieces, target)
            fps, frames = video_info(target)
        except BaseException:
            shutil.rmtree(target.parent)
            raise
        store.add(game, name, target.name, frames / fps, example=True, away=away, home=home)
        print(f"{number}/{len(wanted)} {name}", flush=True)
    print(f"{len(wanted)} example videos: http://localhost:8000")


if __name__ == "__main__":
    main()
