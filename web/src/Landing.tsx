import { useState } from "react";
import { PLAY_NAMES, PLAY_NOTES, type Game, type Play } from "./api";
import { Court3D } from "./Court3D";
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
          <p className="eyebrow"><i aria-hidden="true" /> Basketball play finder · free and open source</p>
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

/** The five plays the app recognizes, each shown by a real example running on a court you can lean. */
function Reel({ reel }: { reel: Shown[] }) {
  const [at, setAt] = useState(0);
  const [held, setHeld] = useState(false);
  const shown = reel.length > 0 ? reel[at % reel.length] : undefined;
  return (
    <div
      className={`reel${held ? " held" : ""}`}
      onPointerEnter={() => setHeld(true)}
      onPointerLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)}
      onBlur={() => setHeld(false)}
    >
      <Court3D paths={shown ? shown.play.diagram : []} onCycle={() => held || setAt((i) => i + 1)} />
      {shown && (
        <>
          <div className="tabs" role="group" aria-label="Kinds of play the app recognizes">
            {reel.map((s, i) => (
              <button key={s.play.id} aria-pressed={i === at % reel.length} onClick={() => setAt(i)}>
                {PLAY_NAMES[s.play.play]}
                {i === at % reel.length && <i key={at} />}
              </button>
            ))}
          </div>
          <div className="about" aria-live="polite" key={shown.play.id}>
            <h2>{PLAY_NAMES[shown.play.play]}</h2>
            <p>{PLAY_NOTES[shown.play.play]}</p>
            <a href={`#/${shown.game.id}`}>
              Watch this one in {shown.game.name.replace(/, set \d+$/, "")}
            </a>
          </div>
        </>
      )}
    </div>
  );
}
