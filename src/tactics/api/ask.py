"""Questions about the plays in plain words, answered from what the app found.

Nothing leaves the computer: a question is read with word patterns into a play, a team, a side of
the court and a way of defending, and the matching plays are counted.
"""

import re
from collections import Counter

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
COVERAGE_WORDS = [("switch", r"switch\w*"), ("drop", r"drop\w*"), ("trap", r"trap\w*|blitz\w*|double\w*")]
SCHEME_WORDS = [("zone", r"zones?\b"), ("man", r"man[ -]to[ -]man|\bman\b(?: defen[cs]e)?")]
SIDE_WORDS = [("left", r"left"), ("right", r"right"), ("middle", r"middle|cent(?:er|re)|top of the key")]
DEFENDING = r"(?:'s)?\s+(?:defen|guard|cover|switch|trap|blitz|drop|play(?:s|ed)? (?:a )?(?:zone|man))"
LABELS = {"switch": "Switch", "drop": "Drop", "trap": "Trap", "man": "Man to man", "zone": "Zone",
          None: "Unclear"}  # fmt: skip
EXAMPLES = [
    "Which team runs the most pick and rolls?",
    "Show me isolations from the left side",
    "How are pick and rolls defended?",
    "What do the Warriors run most?",
]


def library(rows: list[dict]) -> list[dict]:
    """Store rows with the teams named and the defense read, ready to filter and to send."""
    plays = []
    for row in rows:
        codes = ["", ""]
        if row["team0"]:
            codes = [row["team0"], row["home"] if row["team0"] == row["away"] else row["away"]]
        names, team = [row["team_a"], row["team_b"]], row["team"]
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


def _teams(text: str, plays: list[dict]) -> tuple[set[str], set[str]]:
    """Team names in the question that attack, and that defend."""
    known = {name.lower() for p in plays for name in (p["offense"], p["defense"])}
    words = {name: name for name in known if not re.fullmatch(r"team \d", name)}
    for code, (city, name) in TEAMS.items():
        if name.lower() in known:
            words |= {city.lower(): name.lower(), code: name.lower()}
    words |= {nick: TEAMS[code][1].lower() for nick, code in NICKNAMES.items() if TEAMS[code][1].lower() in known}
    offense, defense = set(), set()
    for word, name in sorted(words.items(), key=lambda w: -len(w[0])):
        for hit in re.finditer(rf"(?<![\w]){re.escape(word)}(?![\w])", text):
            before, after = text[: hit.start()], text[hit.end() :]
            defends = re.search(r"(?:against|versus|vs\.?|on)\s+(?:the\s+)?$", before) or re.match(DEFENDING, after)
            (defense if defends else offense).add(name)
            text = text[: hit.start()] + " " * len(word) + text[hit.end() :]
    return offense, defense


def _names(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _plural(count: int, name: str) -> str:
    return f"{count} {name}" if count == 1 else f"{count} {name}s"


def answer(question: str, plays: list[dict]) -> dict:
    text = re.sub(r"\s+", " ", question.lower().replace("’", "'")).strip()
    offense, defense = _teams(text, plays)
    kinds, rest = _take(text, PLAY_WORDS)
    coverages, rest = _take(rest, COVERAGE_WORDS)
    schemes, rest = _take(rest, SCHEME_WORDS)
    sides, rest = _take(rest, SIDE_WORDS)
    about_defense = bool(re.search(r"defen[dcs]|guard|cover", rest))
    how_defended = bool(re.search(r"\bhow\b", rest)) and about_defense or bool(
        re.search(r"(?:what|which) (?:coverage|defen[cs]e)", rest)
    )
    by_team = bool(re.search(r"\b(?:which|what) teams?\b|\bwho\b", rest))
    by_play = not kinds and bool(
        re.search(r"(?:what|which) (?:play|action|set)s?|most common|favou?rite|play mix|\bwhat\b.*\b(?:run|runs|ran|use|uses)\b", rest)
    )
    if how_defended and not kinds and not schemes:
        kinds = ["pick_and_roll"]  # coverage is only read for pick and rolls

    understood = [f"Play: {PLAY_NAMES[k]}" for k in kinds]
    understood += [f"Offense: {name.title()}" for name in sorted(offense)]
    understood += [f"Defense: {name.title()}" for name in sorted(defense)]
    understood += [f"Coverage: {c}" for c in coverages] + [f"Defense: {LABELS[s].lower()}" for s in schemes]
    understood += [f"Side: {s}" for s in sides]
    if not understood and not (by_team or by_play or how_defended):
        return {"question": question, "understood": [], "table": None, "plays": [], "examples": EXAMPLES,
                "answer": "That didn't read as a question about plays. Name a play, a team, a side of "
                          "the court or a way of defending."}  # fmt: skip

    found = [
        p for p in plays
        if (not kinds or p["play"] in kinds)
        and (not offense or p["offense"].lower() in offense)
        and (not defense or p["defense"].lower() in defense)
        and (not coverages or p["coverage"] in coverages)
        and (not schemes or p["scheme"] in schemes)
        and (not sides or p["side"] in sides)
    ]  # fmt: skip
    found.sort(key=lambda p: -p["confidence"])
    what = " and ".join(PLAY_NAMES[k] for k in kinds) if kinds else "play"
    things = what if len(kinds) > 1 else f"{what}s"
    detail = "".join(
        [f" by the {' and '.join(sorted(n.title() for n in offense))}" if offense else "",
         f" against the {' and '.join(sorted(n.title() for n in defense))}" if defense else "",
         f" from the {' or '.join(sides)}" if sides else "",
         f" defended with a {' or '.join(coverages)}" if coverages else "",
         f" against {' or '.join(LABELS[s].lower() for s in schemes)} defense" if schemes else ""]
    )  # fmt: skip

    table, group, least = None, None, bool(re.search(r"least|fewest|rarely", rest))
    if how_defended:
        group = "scheme" if schemes or kinds != ["pick_and_roll"] else "coverage"
        count = Counter(LABELS[p[group]] for p in found)
    elif by_team:
        defending = coverages or schemes or about_defense or re.search(r"\b(?:fac|allow|give|gave|see)", rest)
        group = "defense" if defending and not re.search(r"\bagainst\b", rest) else "offense"
        count = Counter(p[group] for p in found if not re.fullmatch(r"Team \d", p[group]))
    elif by_play:
        group = "play"
        count = Counter(PLAY_NAMES[p["play"]].capitalize() for p in found)
    if group:
        ranked = sorted(
            count.items(), key=lambda item: (item[0] == "Unclear", item[1] if least else -item[1], item[0])
        )
        table = [{"label": label, "count": n} for label, n in ranked[:10]]

    if not found:
        reply = f"No {things}{detail} in the videos analyzed so far."
    elif group in ("coverage", "scheme"):
        clear = [f"{n} read as {label.lower()}" for label, n in count.most_common() if label != "Unclear"]
        reply = f"Of {_plural(len(found), what)}{detail}, {_names(clear) if clear else 'none could be read'}"
        reply += f", and {count['Unclear']} were unclear." if count["Unclear"] and clear else "."
    elif table:
        tied = [row["label"] for row in table if row["count"] == table[0]["count"]]
        each = f"{table[0]['count']} each" if len(tied) > 1 else str(table[0]["count"])
        if group == "play":
            reply = f"{'Least' if least else 'Most'} common play{detail}: {_names(tied).lower()}, {each} of {len(found)}."
        else:
            side = ", counted for the team defending" if group == "defense" else ""
            reply = f"{'Fewest' if least else 'Most'} {things}{detail}{side}: {_names(tied)}, {each}."
    else:
        reply = f"Found {_plural(len(found), what)}{detail}."
    return {"question": question, "understood": understood, "answer": reply, "table": table,
            "plays": found[:60], "examples": []}  # fmt: skip
