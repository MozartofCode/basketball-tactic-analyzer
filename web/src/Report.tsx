import { useEffect, useRef, useState } from "react";
import { clock, getGame, getShared, PLAY_NAMES, publishPlaybook, tagPlay, type Game, type Play, type Shared, type Tags } from "./api";
import { Court, Diagram, place } from "./Diagram";
import { Replies, usePlaybook } from "./Playbook";

type Point = [number, number];

const COLORS: Record<string, string> = {
  pick_and_roll: "#17233c",
  handoff: "#a01f8b",
  isolation: "#c2500c",
  post_up: "#157a4a",
  off_ball_screen: "#1a6fb0",
};
const LOCAL = ["localhost", "127.0.0.1"].includes(location.hostname);
const named = (play: string) => PLAY_NAMES[play] ?? play;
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
  const [watching, setWatching] = useState<{ list: Play[]; at: number } | null>(null);
  const player = useRef<HTMLVideoElement>(null);
  const [shared, setShared] = useState<Shared | null>(null);
  const [copied, setCopied] = useState("");
  const { book, load } = usePlaybook(shared?.id, shared?.key);

  useEffect(() => {
    getGame(id).then(
      setGame,
      (e: Error) => setError(e.message),
    );
    getShared(id).then(setShared, () => {});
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
  const shown = plays.filter((p) => !only || p.play === only);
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

  function tag(play: Play, tags: Tags) {
    const swap = (next: Play) => setGame((g) => g && { ...g, plays: g.plays!.map((p) => (p.id === next.id ? next : p)) });
    const before = play;
    swap({ ...play, ...tags, starred: tags.starred === undefined ? play.starred : Number(tags.starred) });
    tagPlay(play.id, tags).then(
      () => {
        setError("");
        // A shared playbook follows the stars and notes, so the team's link never goes stale.
        if (shared) publishPlaybook(id).then(load, (e: Error) => setError(e.message));
      },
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
  const starred = plays.filter((p) => p.starred).length;
  const link = shared && `${location.origin}/playbook/${shared.id}`;

  function share() {
    publishPlaybook(id).then(
      (made) => (setShared(made), setError("")),
      (e: Error) => setError(e.message),
    );
  }
  function copy(text: string, what: string) {
    navigator.clipboard.writeText(text).then(
      () => setCopied(`${what} copied.${LOCAL ? " It only opens on this computer until the site is online." : ""}`),
      () => setCopied("Copying didn't work. Select the link and copy it."),
    );
  }


  return (
    <main className="coach">
      <header>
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
              </div>
            </section>

          </div>

          <section className="panel team no-print">
            <h2>Team Playbook</h2>
            {!shared && (
              <>
                <p>
                  Star the plays your team should study and add a note to each. Your players get one
                  link with the drawings and your notes, never the footage, and can answer each play.
                </p>
                <button className="primary" onClick={share} disabled={starred === 0}>
                  {starred === 0 ? "Star a play to share" : `Share ${starred} ${starred === 1 ? "play" : "plays"} with your team`}
                </button>
              </>
            )}
            {shared && link && (
              <>
                <p>
                  Send this link to your players. It follows your stars and notes as you change them,
                  and shows the drawings only, never the footage.
                </p>
                <div className="linkrow">
                  <input aria-label="Link for your players" readOnly value={link} onFocus={(e) => e.currentTarget.select()} />
                  <button className="primary" onClick={() => copy(link, "Player link")}>Copy link</button>
                </div>
                <p className="note">
                  The video is deleted after 24 hours, and this report with it. To keep reading replies,{" "}
                  <button className="quiet" onClick={() => copy(`${link}?coach=${shared.key}`, "Coach link")}>
                    copy your private coach link
                  </button>
                  .
                </p>
                <p className="status" role="status">{copied}</p>
                {book && <Replies book={book} />}
              </>
            )}
          </section>

          <section className="panel">
            <h2>Plays</h2>
            <div className="mix no-print" role="group" aria-label="Show one kind of play">
              <button aria-pressed={only === null} onClick={() => setOnly(null)}>All <b>{plays.length}</b></button>
              {mix.length > 1 && mix.map(([play, list]) => (
                <button key={play} aria-pressed={only === play} onClick={() => setOnly(only === play ? null : play)}>
                  {named(play)} <b>{list.length}</b>
                </button>
              ))}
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
                      <tr><th className="no-print">Share</th><th>Clip</th><th>Play</th><th>Note</th></tr>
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
    </main>
  );
}

function Row({ play, tag, watch }: { play: Play; tag: (tags: Tags) => void; watch: () => void }) {
  const [note, setNote] = useState(play.note);
  return (
    <tr>
      <td className="no-print">
        <button
          className="star"
          aria-pressed={Boolean(play.starred)}
          aria-label={`Share ${named(play.play)} at ${clock(play.start)} with your team`}
          onClick={() => tag({ starred: !play.starred })}
        >
          <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 2.5l2.3 4.8 5.2.7-3.8 3.7.9 5.3L10 14.500 5.400 17l.9-5.300L2.500 8l5.200-.700z" /></svg>
        </button>
      </td>
      <td>
        <button className="clip no-print" aria-label={`Watch ${named(play.play)} at ${clock(play.start)}`} onClick={watch}>
          <Diagram paths={play.diagram} />
          {clock(play.start)}
        </button>
        <span className="only-print">{clock(play.start)}</span>
      </td>
      <th>{named(play.play)}</th>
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
    </tr>
  );
}
