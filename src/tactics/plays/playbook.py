"""Court tracks -> the list of plays each team ran, timed against the source video."""

from tactics.plays.events import recognize
from tactics.plays.possessions import split_possessions
from tactics.plays.roles import role_players
from tactics.tracking.schema import CourtTracks


def playbook(tracks: CourtTracks, model) -> list[dict]:
    plays = []
    for possession in split_possessions(tracks, video=True):
        for event in recognize(possession, model):
            plays.append(
                {
                    "play": event.play,
                    "team": possession.team,
                    "start": round(float(possession.start + event.start), 2),
                    "end": round(float(possession.start + event.end), 2),
                    "confidence": round(event.confidence, 2),
                    "roles": role_players(possession, event),
                }
            )
    return plays
