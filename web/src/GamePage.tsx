import { useEffect, useRef, useState } from "react";
import { changeGame, clock, deleteGame, getGame, PLAY_NAMES, sharePlay, type Game, type Play } from "./api";
import { Diagram } from "./Diagram";
import { Progress } from "./Videos";

export function GamePage({ id }: { id: string }) {
  const [game, setGame] = useState<Game | null>(null);
  const [error, setError] = useState("");
  const waiting = !game || game.status === "queued" || game.status === "running";

  useEffect(() => {
    if (!waiting) return;
    let current = true;
    const load = () =>
      getGame(id).then(
        (g) => {
          if (!current) return;
          setGame(g);
          setError("");
        },
        (e: Error) => current && setError(e.message),
      );
    load();
    const timer = setInterval(load, 1000);
    return () => {
      current = false;
      clearInterval(timer);
    };
  }, [id, waiting]);

  useEffect(() => {
    document.title = game ? `${game.name} | Hoop Lens` : "Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, [game]);

  if (!game) return <main className="narrow">{error && <p className="error" role="alert">{error}</p>}</main>;
  if (game.status === "done" && game.plays!.length > 0) {
    return <Playbook game={game} onChange={setGame} />;
  }
  return (
    <main className="narrow">
      <h1>{game.name}</h1>
      {waiting && (
        <>
          <Progress
            label={game.status === "queued" ? "Waiting to start" : game.stage || "Starting"}
            share={game.progress}
          />
          <p>You can leave this page. The analysis keeps going while the app is running.</p>
        </>
      )}
      {game.status === "failed" && <p className="error" role="alert">{game.error}</p>}
      {game.status === "done" && (
        <p>
          No plays were recognized. The app needs at least three seconds of half-court offense
          filmed from the main sideline camera, without close-ups or replays.
        </p>
      )}
      {!waiting && <a className="primary" href="#/analyze">Try another video</a>}
      {!game.example && <Remove game={game} />}
      {error && <p className="error" role="alert">{error}</p>}
    </main>
  );
}

function Playbook({ game, onChange }: { game: Game; onChange: (game: Game) => void }) {
  const plays = game.plays!;
  const [chosen, setChosen] = useState<Play>(plays[0]);
  const [team, setTeam] = useState<0 | 1>(plays[0].team);
  const [started, setStarted] = useState(false);
  const viewer = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const names = [game.team_a, game.team_b];
  const field = team === 0 ? "team_a" : "team_b";

  const groups = new Map<string, Play[]>();
  for (const p of plays.filter((p) => p.team === team)) {
    groups.set(p.play, [...(groups.get(p.play) ?? []), p]);
  }
  const ordered = [...groups].sort((a, b) => b[1].length - a[1].length);

  function watch(play: Play) {
    if (play === chosen && video.current) {
      video.current.currentTime = 0;
      video.current.play().catch(() => {}); // the controls still work if the browser refuses
    }
    setChosen(play);
    setStarted(true);
    // On a narrow screen the player may be scrolled out of view.
    if (viewer.current && viewer.current.getBoundingClientRect().top < 0) {
      viewer.current.scrollIntoView({ block: "start" });
    }
  }

  return (
    <main className="playbook">
      <div className="viewer" ref={viewer}>
        <h1>{game.name}</h1>
        <video
          key={chosen.id}
          ref={video}
          src={`/api/plays/${chosen.id}/clip`}
          controls
          muted
          playsInline
          autoPlay={started}
          preload="auto"
        />
        <div className="now" aria-live="polite">
          <h2>{PLAY_NAMES[chosen.play] ?? chosen.play}</h2>
          <p><span className={`team-${chosen.team}`}>{names[chosen.team]}</span> at {clock(chosen.start)}</p>
          <Share key={chosen.id} play={chosen} />
        </div>
      </div>
      <div className="teams">
        <div className="sides" role="group" aria-label="Team">
          {([0, 1] as const).map((side) => (
            <button key={side} aria-pressed={team === side} onClick={() => setTeam(side)}>
              <img
                src={`/api/games/${game.id}/jersey/${side}`}
                alt=""
                className={`edge-${side}`}
                onError={(e) => (e.currentTarget.hidden = true)}
              />
              <span className={`team-${side}`}>{names[side]}</span>
            </button>
          ))}
        </div>
        <TeamName
          key={team}
          value={names[team]}
          save={(name) =>
            changeGame(game.id, { [field]: name }).then((g) =>
              onChange({ ...game, team_a: g.team_a, team_b: g.team_b }),
            )
          }
        />
        {ordered.length === 0 && <p>No plays found for this team.</p>}
        {ordered.map(([play, clips]) => (
          <section key={play} className="group">
            <h3>
              {PLAY_NAMES[play] ?? play} <span>{clips.length === 1 ? "1 clip" : `${clips.length} clips`}</span>
            </h3>
            <ul>
              {clips.map((p) => (
                <li key={p.id}>
                  <button
                    className="clip"
                    aria-pressed={p === chosen}
                    aria-label={`Watch ${PLAY_NAMES[play]} at ${clock(p.start)}`}
                    onClick={() => watch(p)}
                  >
                    <Diagram paths={p.diagram} />
                    {clock(p.start)}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
        <p className="note">Click a play to watch it. The app misses many plays and gets some wrong.</p>
        {!game.example && <Remove game={game} />}
      </div>
      <Summary game={game} />
    </main>
  );
}

/** Opens the play's card: its drawing in motion, without the footage, on a link to pass on. */
function Share({ play }: { play: Play }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  function share() {
    setBusy(true);
    sharePlay(play.id).then(
      ({ id }) => location.assign(`/play/${id}`),
      (e: Error) => {
        setError(e.message);
        setBusy(false);
      },
    );
  }
  return (
    <p className="share">
      <button className="second" onClick={share} disabled={busy}>Share this play</button>
      <span className="note">Makes an animated drawing you can post. It never shows your video.</span>
      {error && <span className="error" role="alert"> {error}</span>}
    </p>
  );
}

const listed = (items: string[]) =>
  items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;

/** A few sentences on how many of each play the app found for each team. */
function Summary({ game }: { game: Game }) {
  const plays = game.plays!;
  const lines = [game.team_a, game.team_b].map((name, team) => {
    const counts = new Map<string, number>();
    for (const p of plays) if (p.team === team) counts.set(p.play, (counts.get(p.play) ?? 0) + 1);
    const kinds = [...counts].sort((a, b) => b[1] - a[1]);
    const total = kinds.reduce((sum, [, count]) => sum + count, 0);
    if (total === 0) return { name, team, text: " had no plays found." };
    const parts = kinds.map(([play, count]) => {
      const kind = (PLAY_NAMES[play] ?? play).toLowerCase();
      return `${count} ${kind}${count === 1 ? "" : "s"}`;
    });
    let text = ` ran ${total === 1 ? "1 play" : `${total} plays`} that the app found: ${listed(parts)}.`;
    const [top, next] = kinds;
    if (total >= 3 && (!next || top[1] > next[1])) {
      const share = Math.round((top[1] / total) * 100);
      text += ` The ${(PLAY_NAMES[top[0]] ?? top[0]).toLowerCase()} was their most common, ${share}% of them.`;
    }
    return { name, team, text };
  });
  return (
    <section className="summary" aria-labelledby="summary">
      <h2 id="summary">Summary</h2>
      <p>
        Hoop Lens found {plays.length === 1 ? "1 play" : `${plays.length} plays`} in {clock(game.seconds)} of
        video.
      </p>
      {lines.map(({ name, team, text }) => (
        <p key={team}><b className={`team-${team}`}>{name}</b>{text}</p>
      ))}
      <p>
        <a className="primary" href={`#/report/${game.id}`}>Open the coach report</a>
      </p>
      <p className="note">
        The report adds where plays start, outcomes, pick-and-roll defense, notes and a film
        session. These count only what the app found. It misses many plays, so read them as a rough picture,
        not a full scouting report.
      </p>
    </section>
  );
}

function TeamName({ value, save }: { value: string; save: (name: string) => Promise<void> }) {
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState("");
  if (draft === null) {
    return (
      <button className="quiet rename" onClick={() => setDraft(/^Team \d$/.test(value) ? "" : value)}>
        Rename {value}
      </button>
    );
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!draft.trim()) return setDraft(null);
        save(draft).then(() => setDraft(null), (e: Error) => setError(e.message));
      }}
    >
      <input
        autoFocus
        value={draft}
        maxLength={40}
        aria-label={`Name for ${value}`}
        placeholder="Team name"
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => e.key === "Escape" && setDraft(null)}
      />
      <button>Save name</button>
      {error && <p className="error" role="alert">{error}</p>}
    </form>
  );
}

/** Uploads go away after a day; this removes one straight away. */
function Remove({ game }: { game: Game }) {
  const [error, setError] = useState("");
  async function remove() {
    if (!confirm(`Delete "${game.name}" and its clips now? This can't be undone.`)) return;
    try {
      await deleteGame(game.id);
      location.hash = "#/analyze";
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <p className="note">
      This video and its clips are deleted automatically 24 hours after it was added.{" "}
      <button className="quiet" onClick={remove}>Delete it now</button>
      {error && <span className="error" role="alert"> {error}</span>}
    </p>
  );
}
