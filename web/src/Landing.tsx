import { useMemo, useRef, useState } from "react";
import { PLAY_NAMES, PLAY_NOTES, type Game, type Play } from "./api";
import { Count, order, Reveal } from "./motion";
import { TEAMS, useExamples } from "./nba";

type Shown = { play: Play; game: Game };

export function Landing() {
  const { examples } = useExamples();
  const all: Shown[] = (examples ?? []).flatMap((game) => game.plays!.map((play) => ({ play, game })));
  // One real play of each kind, preferring the ones with the most movement to look at.
  const kinds = Object.keys(PLAY_NAMES).map((kind) => ({
    kind,
    shown: all
      .filter((s) => s.play.play === kind)
      .sort((a, b) => moved(b.play) - moved(a.play))[0] as Shown | undefined,
  }));
  const reel = kinds.flatMap((k) => (k.shown ? [k.shown] : []));

  return (
    <main className="landing">
      <section className="hero">
        <div>
          <h1 aria-label="Turn game film into a playbook">
            {"Turn game film into a playbook".split(" ").map((word, i, all) => (
              <span key={i} aria-hidden="true">
                <span style={order(i)} className={i === all.length - 1 ? "mark-up" : undefined}>{word}</span>{" "}
              </span>
            ))}
          </h1>
          <p className="lead">
            Drop in a broadcast clip. Hoop Lens follows all ten players, spots every pick and roll,
            handoff, isolation, post-up and off-ball screen, and hands each one back as its own clip
            with the play drawn on it.
          </p>
          <p className="actions">
            <a className="primary big" href="#/analyze">
              Analyze a video
              <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 10h12M11 5l5 5-5 5" /></svg>
            </a>
            <a className="second big" href="#/teams">Browse 30 teams</a>
          </p>
          <ul className="trust">
            {["No sign-up", "No tracking", "Your video is deleted after 24 hours"].map((promise) => (
              <li key={promise}>
                <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4.5 10.5l3.5 3.5 7.5-8" /></svg>
                {promise}
              </li>
            ))}
          </ul>
        </div>
        <Reel reel={reel} />
      </section>

      <dl className="figures">
        <div><dt><Count value={TEAMS.length} /></dt><dd>NBA teams with examples</dd></div>
        <div><dt><Count value={examples?.length ?? 0} /></dt><dd>example clips</dd></div>
        <div><dt><Count value={all.length} /></dt><dd>plays found in them</dd></div>
        <div><dt><Count value={Object.keys(PLAY_NAMES).length} /></dt><dd>kinds of play recognized</dd></div>
      </dl>

      <Reveal>
        <h2>How it works</h2>
        <ol className="steps">
          <li style={order(0)}>
            <h3>Add a video</h3>
            <p>Footage from the main sideline camera, up to 15 minutes. Replays and close-ups are skipped.</p>
          </li>
          <li style={order(1)}>
            <h3>The app follows the players</h3>
            <p>It maps all ten players onto a top-down court and works out who has the ball.</p>
          </li>
          <li style={order(2)}>
            <h3>Watch each play</h3>
            <p>Plays are grouped by team and kind. Click one to watch it with the players highlighted.</p>
          </li>
        </ol>
      </Reveal>
    </main>
  );
}

/** How far the players with a role travelled, in court feet. */
function moved(play: Play): number {
  return play.diagram
    .filter((p) => p.role)
    .reduce((sum, p) => {
      const [a, b] = [p.points[0], p.points[p.points.length - 1]];
      return sum + Math.hypot(b[0] - a[0], b[1] - a[1]);
    }, 0);
}

/** The five plays the app recognizes, each shown by a real clip that plays by itself, one after another. */
function Reel({ reel }: { reel: Shown[] }) {
  const [at, setAt] = useState(0);
  const bar = useRef<HTMLElement>(null);
  const still = useMemo(() => matchMedia("(prefers-reduced-motion: reduce)").matches, []);
  if (reel.length === 0) return <div className="reel"><div className="screen" /></div>;
  const now = at % reel.length;
  const shown = reel[now];
  return (
    <div className="reel">
      <div className="screen">
        <video
          key={shown.play.id}
          src={`/api/plays/${shown.play.id}/clip`}
          autoPlay={!still}
          controls={still}
          muted
          playsInline
          preload="auto"
          aria-label={`Example clip of ${PLAY_NAMES[shown.play.play].toLowerCase()}`}
          onTimeUpdate={(e) => {
            const v = e.currentTarget;
            bar.current?.style.setProperty("--p", String(v.duration ? v.currentTime / v.duration : 0));
          }}
          onEnded={() => still || setAt(now + 1)}
          onError={() => setAt(now + 1)}
        />
      </div>
      <div className="tabs" role="group" aria-label="Kinds of play the app recognizes">
        {reel.map((s, i) => (
          <button key={s.play.id} aria-pressed={i === now} onClick={() => setAt(i)}>
            {PLAY_NAMES[s.play.play]}
            {i === now && <i key={at} ref={bar} />}
          </button>
        ))}
      </div>
      <div className="about" aria-live="polite" key={shown.play.id}>
        <h2>{PLAY_NAMES[shown.play.play]}</h2>
        <p>{PLAY_NOTES[shown.play.play]}</p>
      </div>
    </div>
  );
}
