import { useState } from "react";
import { PLAY_NAMES, PLAY_NOTES, type Game, type Play } from "./api";
import { Badge } from "./Badge";
import { Court3D } from "./Court3D";
import { Diagram } from "./Diagram";
import { Count, order, Reveal, tilt } from "./motion";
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
          <h1 aria-label="See the plays each team ran">
            {"See the plays each team ran".split(" ").map((word, i) => (
              <span key={i} aria-hidden="true"><span style={order(i)}>{word}</span> </span>
            ))}
          </h1>
          <p className="lead">
            Add broadcast footage of a basketball game. Get every pick and roll, handoff, isolation,
            post-up and off-ball screen as its own clip, drawn the way a coach would draw it.
          </p>
          <p className="actions">
            <a className="primary" href="#/analyze">Analyze a video</a>
            <a className="second" href="#/teams">Browse 30 teams</a>
          </p>
          <p className="note">Runs on this computer. Your videos never leave it.</p>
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

      <Reveal>
        <h2>What it recognizes</h2>
        <ul className="kinds-grid">
          {kinds.map(({ kind, shown }, i) => (
            <li key={kind} className="tilt" style={order(i)} {...tilt}>
              <Diagram paths={shown ? shown.play.diagram : []} />
              <h3>{PLAY_NAMES[kind]}</h3>
              <p>{PLAY_NOTES[kind]}</p>
              {shown && <a href={`#/${shown.game.id}`}>From {shown.game.name.replace(/, set \d+$/, "")}</a>}
            </li>
          ))}
        </ul>
      </Reveal>

      <Reveal>
        <h2>Start with a team</h2>
        {(["East", "West"] as const).map((side) => (
          <div key={side} className="marquee">
            <ul>
              {[0, 1].flatMap((copy) =>
                TEAMS.filter((t) => t.conference === side).map((t) => (
                  <li key={t.code + copy} aria-hidden={copy === 1 || undefined}>
                    <a
                      href={`#/teams/${t.code}`}
                      tabIndex={copy === 1 ? -1 : undefined}
                      style={{ "--team": t.color } as React.CSSProperties}
                    >
                      <Badge team={t} /> {t.city} {t.name}
                    </a>
                  </li>
                )),
              )}
            </ul>
          </div>
        ))}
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

/** Real plays from the examples, run one after another on a court you can lean with the mouse. */
function Reel({ reel }: { reel: Shown[] }) {
  const [at, setAt] = useState(0);
  const [held, setHeld] = useState(false);
  const shown = reel.length > 0 ? reel[at % reel.length] : undefined;
  return (
    <div
      className="reel"
      onPointerEnter={() => setHeld(true)}
      onPointerLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)}
      onBlur={() => setHeld(false)}
    >
      <Court3D paths={shown ? shown.play.diagram : []} onCycle={() => held || setAt((i) => i + 1)} />
      {shown && (
        <>
          <div className="tabs" role="group" aria-label="Play shown">
            {reel.map((s, i) => (
              <button key={s.play.id} aria-pressed={i === at % reel.length} onClick={() => setAt(i)}>
                {PLAY_NAMES[s.play.play]}
              </button>
            ))}
          </div>
          <p className="caption" aria-live="polite">
            A real {PLAY_NAMES[shown.play.play].toLowerCase()} from{" "}
            <a href={`#/${shown.game.id}`}>{shown.game.name.replace(/, set \d+$/, "")}</a>
          </p>
        </>
      )}
    </div>
  );
}
