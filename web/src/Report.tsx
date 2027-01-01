import { useEffect, useRef, useState } from "react";
import { clock, getGame, PLAY_NAMES, tagPlay, type Game, type Path, type Play, type Tags } from "./api";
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
const COVERAGES: Record<string, string> = {
  switch: "Switch",
  drop: "Drop",
  hedge: "Hedge",
  trap: "Trap",
  under: "Under",
};
const COLORS: Record<string, string> = {
  pick_and_roll: "#17233c",
  handoff: "#a01f8b",
  isolation: "#c2500c",
  post_up: "#157a4a",
  off_ball_screen: "#1a6fb0",
};
const RATE = 5; // points a second in a play's paths
const BASKET: Point = [5.25, 25];

const named = (play: string) => PLAY_NAMES[play] ?? play;
const gap = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const when = (path: Path, step: number) =>
  path.points[Math.min(Math.max(step - (path.from ?? 0), 0), path.points.length - 1)];

/**
 * How the defense seems to have played a pick and roll, from where the two defenders went.
 * A rule of thumb that has not been checked against labeled games, so it is shown as a guess.
 */
function guess(play: Play): string {
  if (play.play !== "pick_and_roll") return "";
  const [handler, screener] = play.diagram.filter((p) => p.role);
  const defenders = play.diagram.filter((p) => !p.offense);
  if (!handler || !screener || screener.mark === undefined || defenders.length < 2) return "";
  const screen = (screener.from ?? 0) + screener.mark;
  const [before, after] = [Math.max(screen - RATE, 0), screen + 7];
  const nearest = (target: Path, step: number, skip?: Path) =>
    defenders
      .filter((d) => d !== skip)
      .reduce((best, d) =>
        gap(when(d, step), when(target, step)) < gap(when(best, step), when(target, step)) ? d : best,
      );
  const onBall = nearest(handler, before);
  const onScreener = nearest(screener, before, onBall);
  // A switch: the screener's defender ends up guarding the ball.
  const reach = gap(when(onScreener, after), when(handler, after));
  if (reach < gap(when(onBall, after), when(handler, after)) && reach < gap(when(onScreener, after), when(screener, after))) {
    return "switch";
  }
  // Otherwise the screener's defender either waits near the basket or comes up to the screen.
  const sag = gap(when(screener, screen), BASKET) - gap(when(onScreener, screen), BASKET);
  return sag > 4 ? "drop" : "hedge";
}

const covered = (play: Play) => play.coverage || guess(play);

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

function save(text: string, name: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

/** One game for a coaching staff: what each team ran, where, how it went, and a film session. */
export function Report({ id }: { id: string }) {
  const [game, setGame] = useState<Game | null>(null);
  const [error, setError] = useState("");
  const [team, setTeam] = useState<0 | 1>(0);
  const [only, setOnly] = useState<string | null>(null);
  const [starred, setStarred] = useState(false);
  const [watching, setWatching] = useState<{ list: Play[]; at: number } | null>(null);
  const player = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    getGame(id).then(
      (g) => {
        setGame(g);
        if (g.plays?.length && !g.plays.some((p) => p.team === 0)) setTeam(1);
      },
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
  const all = game.plays;
  const plays = all.filter((p) => p.team === team);
  const mix = groups(plays, (p) => p.play);
  const shown = plays.filter((p) => (!only || p.play === only) && (!starred || p.starred));
  const film = all.filter((p) => p.starred);
  const rolls = plays.filter((p) => p.play === "pick_and_roll" && covered(p));
  const guessed = rolls.filter((p) => !p.coverage).length;
  const starts = plays.flatMap((p) => {
    const main = p.diagram.find((path) => path.role);
    return main ? [{ play: p, at: place(main.points[0] as Point) }] : [];
  });
  const sides = [0, 0, 0]; // left of the lane, in line with it, right of it
  for (const { at } of starts) sides[at[0] < 17 ? 0 : at[0] > 33 ? 2 : 1]++;
  const reel = (list: Play[]) => `/api/games/${game.id}/reel?plays=${list.map((p) => p.id).join(",")}`;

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

  function numbers() {
    const cell = (value: string | number) => `"${String(value).replaceAll('"', '""')}"`;
    const rows = all.map((p) => [
      clock(p.start), names[p.team], named(p.play), OUTCOMES[p.outcome] ?? "",
      COVERAGES[covered(p)] ?? "", p.play === "pick_and_roll" && covered(p) ? (p.coverage ? "no" : "yes") : "",
      p.starred ? "yes" : "", p.note,
    ]);
    const head = ["Time", "Team", "Play", "Outcome", "Pick-and-roll defense", "Defense is a guess", "Film session", "Note"];
    save([head, ...rows].map((r) => r.map(cell).join(",")).join("\r\n"), `${game!.name} plays.csv`);
  }

  const now = watching?.list[watching.at];

  return (
    <main className="coach">
      <header>
        <p className="no-print"><a href={`#/${game.id}`}>← Back to the clips</a></p>
        <h1>Coach Report</h1>
        <p className="lead">
          {game.name} · {clock(game.seconds)} of video · {all.length === 1 ? "1 play" : `${all.length} plays`} found
        </p>
        <div className="actions no-print">
          <div className="segments" role="group" aria-label="Team">
            {([0, 1] as const).map((side) => (
              <button key={side} aria-pressed={team === side} onClick={() => setTeam(side)}>
                {names[side]}
              </button>
            ))}
          </div>
          <button className="second" onClick={() => print()}>Print</button>
          <button className="second" onClick={numbers}>Download numbers</button>
        </div>
        <p className="note">
          The app finds about a third of the plays and gets some wrong, so use this to guide your own
          viewing of the film rather than as a full count.
        </p>
        {error && <p className="error" role="alert">{error}</p>}
      </header>

      {plays.length === 0 && <p>No plays were found for {names[team]}.</p>}

      {plays.length > 0 && (
        <>
          <section>
            <h2><span className={`team-${team}`}>{names[team]}</span>: Play Mix</h2>
            <div className="scroll">
              <table>
                <thead>
                  <tr><th>Play</th><th>Found</th><th>Share</th><th>Scored</th><th>Points per play</th></tr>
                </thead>
                <tbody>
                  {mix.map(([play, list]) => {
                    const share = list.length / plays.length;
                    const result = tally(list);
                    return (
                      <tr key={play}>
                        <th>{named(play)}</th>
                        <td>{list.length}</td>
                        <td><i className="bar" style={{ width: `${share * 4}rem` }} />{Math.round(share * 100)}%</td>
                        <td>{result.scored}</td>
                        <td>{result.each}</td>
                      </tr>
                    );
                  })}
                  <tr>
                    <th>All plays</th><td>{plays.length}</td><td>100%</td>
                    <td>{tally(plays).scored}</td><td>{tally(plays).each}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p className="note">
              Scored and points per play count only the plays you give an outcome under Every Play.
              Free throws are not counted.
            </p>
          </section>

          <section>
            <h2>Where Plays Start</h2>
            <div className="startmap">
              <svg className="diagram" viewBox="-1 -1 52 49" role="img" aria-label="Half court with a dot where each play's main player started">
                <Court />
                {starts.map(({ play, at }) => (
                  <circle key={play.id} className="start" cx={at[0]} cy={at[1]} r="1.5" fill={COLORS[play.play] ?? "#17233c"} />
                ))}
              </svg>
              <div>
                <p>
                  Facing the basket, {names[team]} started {sides[0]} on the left, {sides[1]} in the
                  middle and {sides[2]} on the right.
                </p>
                <p className="key">
                  {mix.map(([play]) => (
                    <span key={play}><i style={{ background: COLORS[play] ?? "#17233c" }} />{named(play)}</span>
                  ))}
                </p>
                <p className="note">Each dot is where the play's main player was when it began.</p>
              </div>
            </div>
          </section>

          {rolls.length > 0 && (
            <section>
              <h2>How {names[1 - team]} Defended the Pick and Roll</h2>
              <div className="scroll">
                <table>
                  <thead><tr><th>Defense</th><th>Times</th><th>Scored</th><th>Points per play</th></tr></thead>
                  <tbody>
                    {groups(rolls, covered).map(([kind, list]) => (
                      <tr key={kind}>
                        <th>{COVERAGES[kind]}</th><td>{list.length}</td>
                        <td>{tally(list).scored}</td><td>{tally(list).each}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="note">
                {guessed > 0 &&
                  `${guessed} of ${rolls.length} ${guessed === 1 ? "is" : "are"} the app's guess from where the defenders moved. The guess is a rule of thumb that has not been tested, so check it against the clip and set it yourself under Every Play. `}
                Switch: the defenders trade players. Drop: the screener's defender waits near the
                basket. Hedge: the screener's defender comes up to the screen.
              </p>
            </section>
          )}

          <section>
            <h2>Every Play</h2>
            <div className="actions no-print">
              <div className="mix" role="group" aria-label="Show one kind of play">
                <button aria-pressed={only === null} onClick={() => setOnly(null)}>All <b>{plays.length}</b></button>
                {mix.map(([play, list]) => (
                  <button key={play} aria-pressed={only === play} onClick={() => setOnly(only === play ? null : play)}>
                    {named(play)} <b>{list.length}</b>
                  </button>
                ))}
                <button aria-pressed={starred} onClick={() => setStarred(!starred)}>★ Film session only</button>
              </div>
              {shown.length > 0 && (
                <a className="second" href={reel(shown)} download>
                  Download {shown.length === 1 ? "this clip" : `these ${shown.length} clips as one video`}
                </a>
              )}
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
                  <b>{named(now.play)}</b>, <span className={`team-${now.team}`}>{names[now.team]}</span> at {clock(now.start)}
                  {watching!.list.length > 1 && ` · clip ${watching!.at + 1} of ${watching!.list.length}`}
                  {now.note && ` · ${now.note}`}
                </p>
              </div>
            )}
            {shown.length === 0 && <p>No plays match.</p>}
            {shown.length > 0 && (
              <div className="scroll">
                <table className="tags">
                  <thead>
                    <tr><th>Clip</th><th>Play</th><th>Outcome</th><th>Defense</th><th>Note</th><th>Film</th></tr>
                  </thead>
                  <tbody>
                    {shown.map((p) => (
                      <Row key={p.id} play={p} tag={(tags) => tag(p, tags)} watch={() => watch([p])} />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      <section>
        <h2>Film Session</h2>
        {film.length === 0 ? (
          <p className="note">Press the star on a play to add it here, with your note, for showing to players.</p>
        ) : (
          <>
            <ol className="film">
              {film.map((p) => (
                <li key={p.id}>
                  <b>{named(p.play)}</b>, <span className={`team-${p.team}`}>{names[p.team]}</span> at {clock(p.start)}
                  {p.outcome && ` · ${OUTCOMES[p.outcome]}`}
                  {p.note && ` · ${p.note}`}
                </li>
              ))}
            </ol>
            <div className="actions no-print">
              <button className="primary" onClick={() => watch(film)}>
                Play {film.length === 1 ? "the clip" : `all ${film.length} clips`}
              </button>
              <a className="second" href={reel(film)} download>Download as one video</a>
            </div>
          </>
        )}
      </section>
    </main>
  );
}

function Row({ play, tag, watch }: { play: Play; tag: (tags: Tags) => void; watch: () => void }) {
  const [note, setNote] = useState(play.note);
  const hint = guess(play);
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
      <td>
        <select className="no-print" aria-label="Outcome" value={play.outcome} onChange={(e) => tag({ outcome: e.target.value })}>
          <option value="">Not set</option>
          {Object.entries(OUTCOMES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <span className="only-print">{OUTCOMES[play.outcome] ?? ""}</span>
      </td>
      <td>
        {play.play === "pick_and_roll" && (
          <>
            <select className="no-print" aria-label="Pick-and-roll defense" value={play.coverage} onChange={(e) => tag({ coverage: e.target.value })}>
              <option value="">{hint ? `${COVERAGES[hint]} (guess)` : "Not set"}</option>
              {Object.entries(COVERAGES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
            <span className="only-print">
              {play.coverage ? COVERAGES[play.coverage] : hint ? `${COVERAGES[hint]} (guess)` : ""}
            </span>
          </>
        )}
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
          aria-label={play.starred ? "Remove from the film session" : "Add to the film session"}
          onClick={() => tag({ starred: !play.starred })}
        >
          ★
        </button>
      </td>
    </tr>
  );
}
