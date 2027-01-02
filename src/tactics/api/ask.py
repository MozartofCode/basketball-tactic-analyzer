"""Questions about the plays in plain words, answered from what the app found.

Nothing leaves the computer: a question is read with word patterns into a play, a team, a side of
the court and a way of defending, and the matching plays are counted.
"""

import re
from collections import Counter
from difflib import get_close_matches
from itertools import pairwise

from tactics.plays.defense import read

TEAMS = {
    "atl": ("Atlanta", "Hawks"), "bkn": ("Brooklyn", "Nets"), "bos": ("Boston", "Celtics"),
    "cha": ("Charlotte", "Hornets"), "chi": ("Chicago", "Bulls"), "cle": ("Cleveland", "Cavaliers"),
    "dal": ("Dallas", "Mavericks"), "den": ("Denver", "Nuggets"), "det": ("Detroit", "Pistons"),
    "gsw": ("Golden State", "Warriors"), "hou": ("Houston", "Rockets"), "ind": ("Indiana", "Pacers"),
    "lac": ("LA Clippers", "Clippers"), "lal": ("Los Angeles Lakers", "Lakers"),
    "mem": ("Memphis", "Grizzlies"), "mia": ("Miami", "Heat"), "mil": ("Milwaukee", "Bucks"),
    "min": ("Minnesota", "Timberwolves"), "nop": ("New Orleans", "Pelicans"),
    "nyk": ("New York", "Knicks"), "okc": ("Oklahoma City", "Thunder"), "orl": ("Orlando", "Magic"),
    "phi": ("Philadelphia", "76ers"), "phx": ("Phoenix", "Suns"), "por": ("Portland", "Trail Blazers"),
    "sac": ("Sacramento", "Kings"), "sas": ("San Antonio", "Spurs"), "tor": ("Toronto", "Raptors"),
    "uta": ("Utah", "Jazz"), "was": ("Washington", "Wizards"),
}  # fmt: skip
CODES = {"okc", "gsw", "nyk", "lal", "lac", "phx", "nop", "sas"}  # not also everyday words
NICKNAMES = {
    "cavs": "cle", "mavs": "dal", "sixers": "phi", "wolves": "min", "blazers": "por", "pels": "nop",
    "dubs": "gsw",
}

PLAY_NAMES = {
    "pick_and_roll": "pick and roll", "handoff": "handoff", "isolation": "isolation",
    "post_up": "post-up", "off_ball_screen": "off-ball screen",
}  # fmt: skip
# Off-ball screens first, so that "off-ball screen" is not read as a ball screen.
PLAY_WORDS = [
    ("off_ball_screen", r"off[ -]?(?:the[ -])?ball(?: screens?| actions?)?|pin[ -]?downs?|away screens?|flares?"),
    ("pick_and_roll", (r"pick[ -]?(?:and|&|n|'n')[ -]?(?:rolls?|pops?)|\bpnrs?\b|\bp&rs?\b"
                       r"|(?:on[ -])?ball[ -]screens?|screen[ -]and[ -]rolls?|\bpicks?\b")),
    ("handoff", r"hand[ -]?offs?|\bdhos?\b"),
    ("isolation", r"\biso(?:s|lations?)?\b|one[ -]on[ -]one|1[ -]on[ -]1"),
    ("post_up", r"post[ -]?ups?|\bpost(?:s|ing)?\b|back(?:ing|s)?[ -]?downs?"),
]  # fmt: skip
COVERAGE_WORDS = [("switch", r"switch\w*"), ("stay", r"stay\w*|no[ -]switch\w*|drop\w*|fight\w* (?:over|through)")]
SCHEME_WORDS = [("zone", r"zones?\b"), ("man", r"man[ -]to[ -]man|\bman\b(?: defen[cs]e)?")]
SIDE_WORDS = [("left", r"left"), ("right", r"right"), ("middle", r"middle|cent(?:er|re)|top of the key")]
DEFENDING = r"(?:'s)?\s+(?:defen|guard|cover|switch|stay|play(?:s|ed)? (?:a )?(?:zone|man))"
LABELS = {"switch": "Switch", "stay": "Stay", "man": "Man to man", "zone": "Zone",
          None: "Unclear"}  # fmt: skip
EXAMPLES = [
    "Which team runs the most pick and rolls?",
    "Where do isolations start?",
    "How are pick and rolls defended?",
    "How often do the Bucks run pick and roll?",
    "Celtics vs Knicks off-ball screens",
    "Show the 3 clearest post-ups",
]
# Words a question is likely to use, so that a misspelled one can be put right.
VOCABULARY = [
    "pick", "roll", "rolls", "screen", "screens", "handoff", "handoffs", "isolation", "isolations",
    "post", "posts", "ball", "switch", "switches", "switched", "stay", "stays", "stayed", "zone", "defense", "defend", "defended", "defends", "guard",
    "guards", "cover", "coverage", "against", "versus", "compare", "left", "right", "middle",
    "center", "which", "where", "often", "percent", "share", "most", "least", "fewest", "common",
    "favorite", "clearest", "longest", "shortest", "many",
]  # fmt: skip
# Everyday words that must never be "corrected" into one of the above.
COMMON = {
    "the", "and", "for", "from", "with", "what", "when", "does", "did", "are", "was", "were", "has",
    "have", "had", "run", "runs", "ran", "use", "uses", "man", "team", "teams", "play", "plays",
    "show", "how", "who", "game", "games", "video", "videos", "their", "there", "side", "sides",
    "start", "starts", "top", "best", "first", "that", "this", "they", "them", "than", "then",
    "into", "over", "off", "out", "not", "any", "all", "its",
}  # fmt: skip
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "ten": 10}


def library(rows: list[dict]) -> list[dict]:
    """Store rows with the teams named and the defense read, ready to filter and to send."""
    # One spelling for each team, however a video's owner typed it: the league's for an NBA team,
    # otherwise the first one seen. "celtics" and "Celtics" are then counted together.
    spelled = {name.lower(): name for _, name in TEAMS.values()}
    plays = []
    for row in rows:
        codes = ["", ""]
        if row["team0"]:
            codes = [row["team0"], row["home"] if row["team0"] == row["away"] else row["away"]]
        names = [spelled.setdefault(n.strip().lower(), n.strip()) for n in (row["team_a"], row["team_b"])]
        team = row["team"]
        kept = ("id", "game", "game_name", "play", "team", "start", "end", "confidence", "diagram")
        plays.append(
            {k: row[k] for k in kept}
            | {"offense": names[team], "defense": names[1 - team],
               "offense_code": codes[team], "defense_code": codes[1 - team]}
            | read(row["play"], row["diagram"])
        )  # fmt: skip
    return plays


def _take(text: str, words: list[tuple[str, str]]) -> tuple[list[str], str]:
    """The keys whose pattern is in `text`, and the text with those words blanked out."""
    found = []
    for key, pattern in words:
        text, count = re.subn(pattern, " _ ", text)
        if count:
            found.append(key)
    return found, text


def _aliases(plays: list[dict]) -> dict[str, str]:
    """Every way to write a team that appears in the videos: name, city, code or nickname."""
    known = {name.lower() for p in plays for name in (p["offense"], p["defense"])}
    words = {name: name for name in known if not re.fullmatch(r"team \d", name)}
    for code, (city, name) in TEAMS.items():
        if name.lower() in known:
            words |= {city.lower(): name.lower()}
            if code in CODES:
                words[code] = name.lower()
    return words | {n: TEAMS[c][1].lower() for n, c in NICKNAMES.items() if TEAMS[c][1].lower() in known}


def _spell(text: str, aliases: dict[str, str]) -> str:
    """Put right the longer words that are one slip away from a word the reader knows."""
    known = set(VOCABULARY) | {part for alias in aliases for part in alias.split()}

    def fix(word: re.Match) -> str:
        if word[0] in known or word[0] in COMMON or len(word[0]) < 3:
            return word[0]
        alike = [w for w in known if w[0] == word[0][0]]  # a slip rarely changes the first letter
        return (get_close_matches(word[0], alike, 1, 0.8) or [word[0]])[0]

    return re.sub(r"[a-z]+", fix, text)


def _teams(text: str, aliases: dict[str, str]) -> tuple[set[str], set[str], list[str], bool]:
    """Teams in the question: attacking, defending, the two of one video, and whether they are compared."""
    hits = []
    for word, name in sorted(aliases.items(), key=lambda w: -len(w[0])):
        for hit in re.finditer(rf"(?<![\w]){re.escape(word)}(?![\w])", text):
            hits.append((hit.start(), hit.end(), name))
            text = text[: hit.start()] + " " * len(word) + text[hit.end() :]
    hits.sort()
    offense, defense, video, compared = set(), set(), [], "compar" in text
    for i, (start, end, name) in enumerate(hits):
        joins = [text[a[1] : b[0]] for a, b in pairwise(hits) if (start, end, name) in (a, b)]
        if any(re.fullmatch(r"\s+at\s+(?:the\s+)?", gap) for gap in joins):
            video.append(name)  # "Knicks at Heat" names a video
        elif any(re.fullmatch(r"\s*(?:,|vs\.?|versus|or|and|to|with)\s+(?:the\s+)?", gap) for gap in joins):
            offense.add(name)
            compared = True
        elif re.search(r"(?:against|versus|vs\.?|on)\s+(?:the\s+)?$", text[:start]) or re.match(DEFENDING, text[end:]):
            defense.add(name)
        else:
            offense.add(name)
    return offense, defense, video, compared and len(offense) > 1


def _names(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _plural(count: int, name: str) -> str:
    return f"{count} {name}" if count == 1 else f"{count} {name}s"


def answer(question: str, plays: list[dict]) -> dict:
    aliases = _aliases(plays)
    written = {name.lower(): name for p in plays for name in (p["offense"], p["defense"])}

    def show(name: str) -> str:
        """A team as its video names it: "76ers", not "76Ers"."""
        return written.get(name, name.title())

    text = _spell(re.sub(r"\s+", " ", question.lower().replace("’", "'")).strip(), aliases)
    offense, defense, video, compared = _teams(text, aliases)
    kinds, rest = _take(text, PLAY_WORDS)
    if not kinds and re.search(r"\bscreens?\b", rest):
        kinds = ["pick_and_roll", "off_ball_screen"]
    coverages, rest = _take(rest, COVERAGE_WORDS)
    schemes, rest = _take(rest, SCHEME_WORDS)
    by_side = bool(re.search(r"\bwhere\b|(?:which|what) sides?", rest))
    sides, rest = _take(rest, SIDE_WORDS)
    about_defense = bool(re.search(r"defen[dcs]|guard|cover", rest))
    how_defended = bool(re.search(r"\bhow\b", rest)) and about_defense or bool(
        re.search(r"(?:what|which) (?:coverage|defen[cs]e)", rest)
    )
    by_team = compared or bool(re.search(r"\b(?:which|what) teams?\b|\bwho\b", rest))
    by_play = not kinds and bool(
        re.search(r"(?:what|which) (?:play|action|set)s?|most common|favou?rite|play mix|\bwhat\b.*\b(?:run|runs|ran|use|uses)\b", rest)
    )
    share = bool(kinds or coverages) and bool(re.search(r"how often|how much|percent|share\b|%", rest))
    best = bool(re.search(r"clear|best|cleanest|surest|confident|textbook", rest))
    length = re.search(r"longest|shortest|quickest", rest)
    limit = re.search(r"\b(?:top|show|first|best|give me)?\s*(\d{1,2}|" + "|".join(NUMBERS) + r")\b", rest)
    limit = (NUMBERS.get(limit[1]) or int(limit[1])) if limit and (best or length or "top" in rest) else None
    if how_defended and not kinds and not schemes:
        kinds = ["pick_and_roll"]  # coverage is only read for pick and rolls

    grouped = how_defended or by_team or by_side or by_play  # a count, not a list of clips
    understood = [f"Play: {PLAY_NAMES[k]}" for k in kinds]
    understood += [f"Video: {' at '.join(show(n) for n in video)}"] if video else []
    understood += [f"Offense: {show(name)}" for name in sorted(offense)]
    understood += [f"Defense: {show(name)}" for name in sorted(defense)]
    understood += [f"Coverage: {c}" for c in coverages] + [f"Defense: {LABELS[s].lower()}" for s in schemes]
    understood += [f"Side: {s}" for s in sides]
    if not grouped:
        understood += ["Clearest first"] if best else [f"{length[0].capitalize()} first"] if length else []
    named = kinds or offense or defense or video or coverages or schemes or sides
    if not named and re.search(r"\bplayers?\b|\bscorers?\b|\bshooters?\b|\bmvp\b", rest):
        return {"question": question, "understood": [], "table": None, "plays": [], "examples": EXAMPLES,
                "answer": "Hoop Lens reads plays and teams, not single players. Ask about a play, a "
                          "team, a side of the court or a way of defending."}  # fmt: skip
    if not understood and not (by_team or by_play or how_defended or by_side):
        return {"question": question, "understood": [], "table": None, "plays": [], "examples": EXAMPLES,
                "answer": "That didn't read as a question about plays. Name a play, a team, a side of "
                          "the court or a way of defending."}  # fmt: skip

    def matches(p: dict, kind: bool = True, cover: bool = True) -> bool:
        return (
            (not kind or not kinds or p["play"] in kinds)
            and (not offense or p["offense"].lower() in offense)
            and (not defense or p["defense"].lower() in defense)
            and (not video or {p["offense"].lower(), p["defense"].lower()} >= set(video))
            and (not cover or not coverages or p["coverage"] in coverages)
            and (not schemes or p["scheme"] in schemes)
            and (not sides or p["side"] in sides)
        )

    found = [p for p in plays if matches(p)]
    found.sort(key=lambda p: -p["confidence"])
    if length:
        found.sort(key=lambda p: (p["end"] - p["start"]) * (-1 if length[0] == "longest" else 1))
    if (best or length) and not limit:
        limit = 1 if re.search(r"\b(?:the|a) (?:\w+ )?(?:clearest|best|longest|shortest|quickest)\b", rest) else 5
    if limit and not grouped:
        found = found[:limit]
    what = PLAY_NAMES[kinds[0]] if len(kinds) == 1 else "play"
    things = " and ".join(f"{PLAY_NAMES[k]}s" for k in kinds) if kinds else "plays"

    def counted(count: int) -> str:
        return f"{count} {things}" if len(kinds) > 1 else _plural(count, what)

    teams = sorted(show(n) for n in offense)
    covered = " defended " + " or ".join("without a switch" if c == "stay" else "with a switch" for c in coverages)
    detail = "".join(
        [f" by the {(' or the ' if compared else ' and the ').join(teams)}" if offense else "",
         f" against the {' and the '.join(sorted(show(n) for n in defense))}" if defense else "",
         f" in {' at '.join(show(n) for n in video)} videos" if video else "",
         f" from the {' or '.join(sides)}" if sides else "",
         covered if coverages else "",
         f" against {' or '.join(LABELS[s].lower() for s in schemes)} defense" if schemes else ""]
    )  # fmt: skip

    table, group, least = None, None, bool(re.search(r"least|fewest|rarely", rest))
    if how_defended:
        group = "scheme" if schemes or kinds != ["pick_and_roll"] else "coverage"
        count = Counter(LABELS[p[group]] for p in found)
    elif by_team:
        defending = coverages or schemes or about_defense or re.search(r"\b(?:fac|allow|give|gave|see)", rest)
        group = "defense" if defending and not compared and not re.search(r"\bagainst\b", rest) else "offense"
        count = Counter(p[group] for p in found if not re.fullmatch(r"Team \d", p[group]))
        if compared:
            count = Counter({name: count[name] for name in teams})
    elif by_side:
        group = "side"
        count = Counter(p["side"].capitalize() for p in found if p["side"])
    elif by_play:
        group = "play"
        count = Counter(PLAY_NAMES[p["play"]].capitalize() for p in found)
    if group:
        ranked = sorted(
            count.items(), key=lambda item: (item[0] == "Unclear", item[1] if least else -item[1], item[0])
        )
        table = [{"label": label, "count": n} for label, n in ranked[:10] if label != "Unclear"]

    if not found:
        reply = f"No {things}{detail} in the videos analyzed so far."
    elif group in ("coverage", "scheme"):
        clear = [f"{n} read as {label.lower()}" for label, n in count.most_common() if label != "Unclear"]
        reply = f"Of {counted(len(found))}{detail}, {_names(clear) if clear else 'none could be read'}"
        reply += "."
    elif table:
        tied = [row["label"] for row in table if row["count"] == table[0]["count"]]
        each = f"{table[0]['count']} each" if len(tied) > 1 else str(table[0]["count"])
        if group == "play":
            reply = f"{'Least' if least else 'Most'} common play{detail}: {_names(tied).lower()}, {each} of {len(found)}."
        elif group == "side":
            reply = f"{things.capitalize()}{detail} start {'least' if least else 'most'} from the {_names(tied).lower()}: {each} of {len(found)}."
        elif compared:
            reply = f"{things.capitalize()}: {', '.join(f'{row['label']} {row['count']}' for row in table)}."
        else:
            side = ", counted for the team defending" if group == "defense" else ""
            reply = f"{'Fewest' if least else 'Most'} {things}{detail}{side}: {_names(tied)}, {each}."
    elif share:
        if coverages:  # a share of the pick and rolls, whatever their coverage
            total = sum(matches(p, cover=False) and p["play"] == "pick_and_roll" for p in plays)
            reply = f"{len(found)} of {_plural(total, 'pick and roll')}{detail.replace(covered, '')} were{covered}"
        else:
            total = sum(matches(p, kind=False) for p in plays)
            reply = f"{len(found)} of {_plural(total, 'play')}{detail} were {things}"
        reply += f": {round(100 * len(found) / max(total, 1))}%."
    elif (best or length) and not grouped:
        order = "clearest" if best else length[0]
        reply = f"The {order} {what}{detail}." if len(found) == 1 else f"The {len(found)} {order} {things}{detail}."
    else:
        reply = f"Found {counted(len(found))}{detail}."
    return {"question": question, "understood": understood, "answer": reply, "table": table,
            "plays": found[:60], "examples": []}  # fmt: skip
