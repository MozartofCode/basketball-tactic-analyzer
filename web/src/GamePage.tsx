import { useEffect, useRef, useState } from "react";
import { changeGame, clock, getGame, PLAY_NAMES, type Game, type Play } from "./api";
import { Diagram } from "./Diagram";
import { Progress } from "./Home";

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
    document.title = game ? `${game.name} | Tactic Analyzer` : "Tactic Analyzer";
    return () => void (document.title = "Tactic Analyzer");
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
      {!waiting && <a className="primary" href="#/">Try another video</a>}
      {error && <p className="error" role="alert">{error}</p>}
    </main>
  );
}

function Playbook({ game, onChange }: { game: Game; onChange: (game: Game) => void }) {
  const plays = game.plays!;
  const [chosen, setChosen] = useState<Play>(plays[0]);
  const [started, setStarted] = useState(false);
  const viewer = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const names = [game.team_a, game.team_b];
  const at = plays.indexOf(chosen);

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
        <div className="now">
          <div aria-live="polite">
            <h2>{PLAY_NAMES[chosen.play] ?? chosen.play}</h2>
            <p>
              <span className={`team-${chosen.team}`}>{names[chosen.team]}</span> at {clock(chosen.start)}
              , {Math.round(chosen.confidence * 100)}% model confidence
            </p>
          </div>
          <div className="steps">
            <button disabled={at === 0} onClick={() => watch(plays[at - 1])}>Previous</button>
            <button disabled={at === plays.length - 1} onClick={() => watch(plays[at + 1])}>Next</button>
          </div>
        </div>
        <Timeline game={game} chosen={chosen} names={names} onWatch={watch} />
      </div>
      <div className="teams">
        {([0, 1] as const).map((team) => (
          <TeamPlays
            key={team}
            game={game}
            team={team}
            chosen={chosen}
            onWatch={watch}
            onChange={(g) => onChange({ ...game, team_a: g.team_a, team_b: g.team_b })}
          />
        ))}
        <p className="note">
          These are a computer's best guesses, so some will be wrong and some plays will be missing.
          Isolations are the least reliable.
        </p>
      </div>
    </main>
  );
}

function Timeline({ game, chosen, names, onWatch }: {
  game: Game; chosen: Play; names: string[]; onWatch: (play: Play) => void;
}) {
  const length = Math.max(game.seconds, ...game.plays!.map((p) => p.end));
  return (
    <div className="timeline" role="group" aria-label="Plays in the order they happened">
      {([0, 1] as const).map((team) => (
        <div key={team} className="lane">
          {game.plays!.filter((p) => p.team === team).map((p) => (
            <button
              key={p.id}
              className={`tick bg-${team}`}
              style={{ left: `${(p.start / length) * 100}%`, width: `${((p.end - p.start) / length) * 100}%` }}
              aria-pressed={p === chosen}
              aria-label={`${PLAY_NAMES[p.play]}, ${names[team]}, ${clock(p.start)}`}
              title={`${PLAY_NAMES[p.play]}, ${clock(p.start)}`}
              onClick={() => onWatch(p)}
            />
          ))}
        </div>
      ))}
      <div className="ends"><span>0:00</span><span>{clock(length)}</span></div>
    </div>
  );
}

function TeamPlays({ game, team, chosen, onWatch, onChange }: {
  game: Game; team: 0 | 1; chosen: Play; onWatch: (play: Play) => void; onChange: (game: Game) => void;
}) {
  const field = team === 0 ? "team_a" : "team_b";
  const groups = new Map<string, Play[]>();
  for (const p of game.plays!.filter((p) => p.team === team)) {
    groups.set(p.play, [...(groups.get(p.play) ?? []), p]);
  }
  const ordered = [...groups].sort((a, b) => b[1].length - a[1].length);
  return (
    <section className="team">
      <header>
        <img
          src={`/api/games/${game.id}/jersey/${team}`}
          alt=""
          className={`edge-${team}`}
          onError={(e) => (e.currentTarget.hidden = true)}
        />
        <TeamName value={game[field]} team={team} save={(name) => changeGame(game.id, { [field]: name }).then(onChange)} />
      </header>
      {ordered.length === 0 && <p>No plays recognized for this team.</p>}
      {ordered.map(([play, clips]) => (
        <div key={play} className="group">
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
                  onClick={() => onWatch(p)}
                >
                  <Diagram paths={p.diagram} />
                  {clock(p.start)}
                </button>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}

function TeamName({ value, team, save }: {
  value: string; team: number; save: (name: string) => Promise<void>;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState("");
  if (draft === null) {
    return (
      <>
        <h2 className={`team-${team}`}>{value}</h2>
        <button className="quiet" onClick={() => setDraft(/^Team \d$/.test(value) ? "" : value)}>Rename</button>
      </>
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
