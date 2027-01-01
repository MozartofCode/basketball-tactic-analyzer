import { useEffect, useRef, useState } from "react";
import { clock, getGame, PLAY_NAMES, tagPlay, type Game, type Play, type Tags } from "./api";
import { Court, Diagram, place } from "./Diagram";

type Point = [number, number];

const OUTCOMES: Record<string, string> = {
  made2: "Made 2",
  made3: "Made 3",
  missed: "Missed shot",
  turnover: "Turnover",
  foul: "Foul drawn",
  nothing: "No shot",
};
const POINTS: Record<string, number> = { made2: 2, made3: 3 };
const COLORS: Record<string, string> = {
  pick_and_roll: "#17233c",
  handoff: "#a01f8b",
  isolation: "#c2500c",
  post_up: "#157a4a",
  off_ball_screen: "#1a6fb0",
};
const named = (play: string) => PLAY_NAMES[play] ?? play;
function tally(plays: Play[]) {
  const tagged = plays.filter((p) => p.outcome);
  const scored = tagged.filter((p) => p.outcome in POINTS).length;
  const points = tagged.reduce((sum, p) => sum + (POINTS[p.outcome] ?? 0), 0);
  return {
    tagged: tagged.length,
    scored: tagged.length ? `${scored} of ${tagged.length}` : "–",
    each: tagged.length ? (points / tagged.length).toFixed(2) : "–",
  };
}

function groups<T>(items: T[], key: (item: T) => string): [string, T[]][] {
  const found = new Map<string, T[]>();
  for (const item of items) found.set(key(item), [...(found.get(key(item)) ?? []), item]);
  return [...found].sort((a, b) => b[1].length - a[1].length);
}

/** One game for a coaching staff: what was run, where, and how it went. */
export function Report({ id }: { id: string }) {
  const [game, setGame] = useState<Game | null>(null);
  const [error, setError] = useState("");
  const [only, setOnly] = useState<string | null>(null);
  const [starred, setStarred] = useState(false);
  const [watching, setWatching] = useState<{ list: Play[]; at: number } | null>(null);
  const player = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    getGame(id).then(
      setGame,
      (e: Error) => setError(e.message),
    );
  }, [id]);
  useEffect(() => {
    document.title = game ? `Coach Report: ${game.name} | Hoop Lens` : "Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, [game]);

  if (!game || !game.plays?.length) {
    return (
      <main className="narrow">
        {error && <p className="error" role="alert">{error}</p>}
        {game && (
          <>
            <h1>Coach Report</h1>
            <p>There are no plays to report on for this video yet.</p>
            <a className="primary" href={`#/${game.id}`}>Back to the video</a>
          </>
        )}
      </main>
    );
  }

  const names = [game.team_a, game.team_b];
  const plays = game.plays;
  const mix = groups(plays, (p) => p.play);
  const shown = plays.filter((p) => (!only || p.play === only) && (!starred || p.starred));
  // One dot a play: where its main player started, or the middle of the offense when the drawing
  // names no main player. Dots that would land on each other are moved apart.
  const starts: { play: Play; at: Point }[] = [];
  for (const play of plays) {
    const main = play.diagram.find((path) => path.role);
    const offense = play.diagram.filter((path) => path.offense);
    const from = (main ? [main] : offense).map((path) => path.points[0] as Point);
    if (!from.length) continue;
    const at = place([0, 1].map((n) => from.reduce((sum, point) => sum + point[n], 0) / from.length) as Point);
    while (starts.some((other) => Math.hypot(other.at[0] - at[0], other.at[1] - at[1]) < 3)) at[0] += 3.4;
    starts.push({ play, at });
  }
  const sides = [0, 0, 0]; // left of the lane, in line with it, right of it
  for (const { at } of starts) sides[at[0] < 17 ? 0 : at[0] > 33 ? 2 : 1]++;

  function tag(play: Play, tags: Tags) {
    const swap = (next: Play) => setGame((g) => g && { ...g, plays: g.plays!.map((p) => (p.id === next.id ? next : p)) });
    const before = play;
    swap({ ...play, ...tags, starred: tags.starred === undefined ? play.starred : Number(tags.starred) });
    tagPlay(play.id, tags).then(
      () => setError(""),
      (e: Error) => {
        swap(before);
        setError(e.message);
      },
    );
  }

  function watch(list: Play[]) {
    setWatching({ list, at: 0 });
    requestAnimationFrame(() => player.current?.scrollIntoView({ block: "center", behavior: "smooth" }));
  }

  const now = watching?.list[watching.at];

  const total = tally(plays);

  return (
    <main className="coach">
      <header>
        <p className="no-print"><a href={`#/${game.id}`}>← Back to the clips</a></p>
        <div className="top">
          <div>
            <h1>Coach Report</h1>
            <p className="lead">{game.name}</p>
          </div>
          <button className="primary no-print" onClick={() => print()}>Download report</button>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
      </header>

      <>
          {total.tagged > 0 && (
            <dl className="stats">
              <div><dt>{total.scored}</dt><dd>scored</dd></div>
              <div><dt>{total.each}</dt><dd>points per play</dd></div>
            </dl>
          )}

          <div className="panels">
            <section className="panel">
              <h2>Play Mix</h2>
              <ul className="bars">
                {mix.map(([play, list]) => (
                  <li key={play}>
                    <span>{named(play)}</span>
                    <i><b style={{ width: `${(list.length / plays.length) * 100}%`, background: COLORS[play] }} /></i>
                    <strong>{list.length}</strong>
                  </li>
                ))}
              </ul>
            </section>

            <section className="panel">
              <h2>Where Plays Start</h2>
              <div className="startmap">
                <svg className="diagram" viewBox="-1 -1 52 49" role="img" aria-label="Half court with a dot where each play started">
                  <Court />
                  {starts.map(({ play, at }) => (
                    <circle key={play.id} className="start" cx={at[0]} cy={at[1]} r="1.6" fill={COLORS[play.play] ?? "#17233c"}>
                      <title>{`${named(play.play)}, ${names[play.team]}, ${clock(play.start)}`}</title>
                    </circle>
                  ))}
                </svg>
                <ul className="key">
                  {mix.map(([play]) => (
                    <li key={play}><i style={{ background: COLORS[play] }} />{named(play)}</li>
                  ))}
                </ul>
                <dl className="stats small">
                  {["Left", "Middle", "Right"].map((side, i) => (
                    <div key={side}><dt>{sides[i]}</dt><dd>{side}</dd></div>
                  ))}
                </dl>
              </div>
            </section>

          </div>

          <section className="panel">
            <h2>Plays</h2>
            <div className="mix no-print" role="group" aria-label="Show one kind of play">
              <button aria-pressed={only === null} onClick={() => setOnly(null)}>All <b>{plays.length}</b></button>
              {mix.length > 1 && mix.map(([play, list]) => (
                <button key={play} aria-pressed={only === play} onClick={() => setOnly(only === play ? null : play)}>
                  {named(play)} <b>{list.length}</b>
                </button>
              ))}
              <button aria-pressed={starred} onClick={() => setStarred(!starred)}>★ Starred</button>
            </div>
            {now && (
              <div className="no-print">
                <video
                  key={now.id}
                  ref={player}
                  src={`/api/plays/${now.id}/clip`}
                  controls
                  muted
                  playsInline
                  autoPlay
                  onEnded={() =>
                    watching!.at + 1 < watching!.list.length && setWatching({ ...watching!, at: watching!.at + 1 })
                  }
                />
                <p aria-live="polite">
                  <b>{named(now.play)}</b> · <span className={`team-${now.team}`}>{names[now.team]}</span> · {clock(now.start)}
                  {watching!.list.length > 1 && ` · ${watching!.at + 1} of ${watching!.list.length}`}
                  {now.note && ` · ${now.note}`}
                </p>
              </div>
            )}
            {shown.length === 0 && <p className="note">No plays match.</p>}
            {shown.length > 0 && (
              <div className="scroll">
                <table className="tags">
                    <thead>
                      <tr><th>Clip</th><th>Play</th><th>Team</th><th>Outcome</th><th>Note</th><th>Star</th></tr>
                    </thead>
                    <tbody>
                      {shown.map((p) => (
                        <Row key={p.id} play={p} team={names[p.team]} tag={(tags) => tag(p, tags)} watch={() => watch([p])} />
                      ))}
                    </tbody>
                </table>
              </div>
            )}
          </section>
      </>
    </main>
  );
}

function Row({ play, team, tag, watch }: { play: Play; team: string; tag: (tags: Tags) => void; watch: () => void }) {
  const [note, setNote] = useState(play.note);
  return (
    <tr>
      <td>
        <button className="clip no-print" aria-label={`Watch ${named(play.play)} at ${clock(play.start)}`} onClick={watch}>
          <Diagram paths={play.diagram} />
          {clock(play.start)}
        </button>
        <span className="only-print">{clock(play.start)}</span>
      </td>
      <th>{named(play.play)}</th>
      <td className={`team-${play.team}`}>{team}</td>
      <td>
        <select className="no-print" aria-label="Outcome" value={play.outcome} onChange={(e) => tag({ outcome: e.target.value })}>
          <option value="">Not set</option>
          {Object.entries(OUTCOMES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <span className="only-print">{OUTCOMES[play.outcome] ?? ""}</span>
      </td>
      <td>
        <input
          className="no-print"
          aria-label="Note"
          placeholder="Add a note"
          maxLength={500}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          onBlur={() => note !== play.note && tag({ note })}
          onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
        />
        <span className="only-print">{play.note}</span>
      </td>
      <td>
        <button
          className="star"
          aria-pressed={!!play.starred}
          aria-label={play.starred ? "Remove the star" : "Star this play"}
          onClick={() => tag({ starred: !play.starred })}
        >
          ★
        </button>
      </td>
    </tr>
  );
}
