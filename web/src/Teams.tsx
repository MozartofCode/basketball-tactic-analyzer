import { useEffect, useMemo, useRef, useState } from "react";
import { clock, PLAY_NAMES, type Game } from "./api";
import { Badge } from "./Badge";
import { readName } from "./Clips";
import { READ_COLORS } from "./Defense";
import { Diagram } from "./Diagram";
import { order, tilt } from "./motion";
import { BY_CODE, examplesFor, TEAMS, useExamples, type Team } from "./nba";

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? "" : "s"}`;
const paint = (team: Team) => ({ "--team": team.color, "--accent": team.accent }) as React.CSSProperties;

export function Teams({ code }: { code: string }) {
  const { examples, error } = useExamples();
  const team = BY_CODE.get(code);
  useEffect(() => {
    document.title = team ? `${team.city} ${team.name} | Hoop Lens` : "Teams | Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, [team]);
  return (
    <main className="wide">
      {error && <p className="error" role="alert">{error}</p>}
      {team ? <TeamPage key={team.code} team={team} examples={examples} /> : <Picker />}
    </main>
  );
}

const STEP = 80; // pixels of scrolling or dragging that move the wheel one team

/** A team select screen: flick through the badges, then open the one in the middle. */
function Picker() {
  const [side, setSide] = useState<"All" | "East" | "West">("All");
  const [code, setCode] = useState(() => sessionStorage.getItem("team") ?? TEAMS[0].code);
  const shown = TEAMS.filter((t) => side === "All" || t.conference === side);
  const at = Math.max(shown.findIndex((t) => t.code === code), 0);
  const team = shown[at];
  const drag = useRef<{ from: number; taken: number } | null>(null);
  const dragged = useRef(false); // a drag that moved the wheel must not also count as a click
  const rolled = useRef({ sum: 0, at: 0 });
  // Several steps can arrive before the page redraws, so each one starts from the latest team.
  const go = (step: number) =>
    setCode((now) => {
      const from = Math.max(shown.findIndex((t) => t.code === now), 0);
      return shown[(((from + step) % shown.length) + shown.length) % shown.length].code;
    });
  const open = () => (location.hash = `#/teams/${team.code}`);
  const wheel = useRef<HTMLDivElement>(null);
  const turn = useRef(go);
  turn.current = go;

  useEffect(() => {
    // The further and faster the wheel or trackpad moves, the more teams go by.
    const roll = (e: WheelEvent) => {
      e.preventDefault(); // the wheel turns the teams here, not the page
      const moved = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
      const state = rolled.current;
      if (e.timeStamp - state.at > 250) state.sum = 0; // a new gesture
      state.at = e.timeStamp;
      state.sum += e.deltaMode === 1 ? moved * 33 : moved; // some mice report lines, not pixels
      const steps = Math.trunc(state.sum / STEP);
      if (steps === 0) return;
      state.sum -= steps * STEP;
      turn.current(steps);
    };
    const el = wheel.current!;
    el.addEventListener("wheel", roll, { passive: false });
    return () => el.removeEventListener("wheel", roll);
  }, []);

  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const typing = (e.target as HTMLElement).closest("input");
      if (e.key === "ArrowLeft" && !typing) go(-1);
      if (e.key === "ArrowRight" && !typing) go(1);
      if (e.key === "Enter" && !(e.target as HTMLElement).closest("input, button, a")) open();
    };
    addEventListener("keydown", keys);
    return () => removeEventListener("keydown", keys);
  });

  return (
    <section className="select" style={paint(team)} aria-roledescription="carousel" aria-label="Teams">
      <header className="picker-head">
        <h1>Pick a Team</h1>
        <form
          className="filters"
          onSubmit={(e) => {
            e.preventDefault();
            open();
          }}
        >
          <div className="segments" role="group" aria-label="Conference">
            {(["All", "East", "West"] as const).map((s) => (
              <button type="button" key={s} aria-pressed={side === s} onClick={() => setSide(s)}>
                {s}
              </button>
            ))}
          </div>
        </form>
      </header>

      <div className="chosen" aria-live="polite" key={team.code}>
        <p>{team.conference}ern Conference · {team.division}</p>
        <h2>{team.city} {team.name}</h2>
      </div>

      <div
        className="wheel"
        ref={wheel}
        onPointerDown={(e) => {
          drag.current = { from: e.clientX, taken: 0 };
          dragged.current = false;
        }}
        onPointerMove={(e) => {
          // The wheel follows the pointer: one team for every badge-width dragged.
          if (!drag.current || e.buttons === 0) return;
          const steps = Math.trunc((drag.current.from - e.clientX) / STEP);
          if (steps === drag.current.taken) return;
          go(steps - drag.current.taken);
          drag.current.taken = steps;
          dragged.current = true;
        }}
        onPointerUp={() => (drag.current = null)}
        onPointerLeave={() => (drag.current = null)}
      >
        {shown.map((t, i) => {
          // The shortest way round, so the list wraps like a wheel.
          const half = shown.length / 2;
          const away = ((((i - at + half) % shown.length) + shown.length) % shown.length) - half;
          if (Math.abs(away) > 4) return null;
          return (
            <button
              key={t.code}
              className="slot"
              style={{ "--d": away, "--n": Math.abs(away) } as React.CSSProperties}
              aria-current={away === 0 || undefined}
              aria-label={away === 0 ? `Open ${t.city} ${t.name}` : `${t.city} ${t.name}`}
              tabIndex={away === 0 ? 0 : -1}
              onClick={() => !dragged.current && (away === 0 ? open() : setCode(t.code))}
            >
              <Badge team={t} label />
            </button>
          );
        })}
      </div>

    </section>
  );
}

function TeamPage({ team, examples }: { team: Team; examples: Game[] | null }) {
  const [only, setOnly] = useState<string | null>(null);
  const at = TEAMS.indexOf(team);
  const [before, after] = [TEAMS[(at + TEAMS.length - 1) % TEAMS.length], TEAMS[(at + 1) % TEAMS.length]];
  const games = useMemo(() => (examples ? examplesFor(team.code, examples) : []), [team, examples]);
  // Only the videos where this team ran something, or that are still being analyzed.
  const clips = games.filter((g) => g.plays!.length > 0 || g.status === "queued" || g.status === "running");
  const counts = new Map<string, number>();
  for (const p of clips.flatMap((g) => g.plays!)) counts.set(p.play, (counts.get(p.play) ?? 0) + 1);
  const total = [...counts.values()].reduce((a, b) => a + b, 0);

  const strip = useRef<HTMLUListElement>(null);
  useEffect(() => {
    sessionStorage.setItem("team", team.code); // the picker opens on the team you last looked at
    // Bring this team's tab into view without moving the page itself.
    const list = strip.current;
    const tab = list?.querySelector<HTMLElement>("[aria-current]");
    if (list && tab) list.scrollLeft = tab.offsetLeft - list.offsetLeft - (list.clientWidth - tab.offsetWidth) / 2;
  }, []);

  useEffect(() => {
    const move = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || (e.target as HTMLElement).closest("input, video")) return;
      if (e.key === "ArrowLeft") location.hash = `#/teams/${before.code}`;
      if (e.key === "ArrowRight") location.hash = `#/teams/${after.code}`;
    };
    addEventListener("keydown", move);
    return () => removeEventListener("keydown", move);
  }, [before, after]);

  return (
    <>
      <nav className="strip" aria-label="Teams">
        <ul ref={strip}>
          {TEAMS.map((t) => (
            <li key={t.code}>
              <a
                href={`#/teams/${t.code}`}
                style={paint(t)}
                aria-current={t === team ? "page" : undefined}
                aria-label={`${t.city} ${t.name}`}
              >
                <Badge team={t} label />
              </a>
            </li>
          ))}
        </ul>
      </nav>
      <header
        className="banner"
        style={paint(team)}
        onPointerMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          e.currentTarget.style.setProperty("--px", ((e.clientX - box.left) / box.width - 0.5).toFixed(2));
          e.currentTarget.style.setProperty("--py", ((e.clientY - box.top) / box.height - 0.5).toFixed(2));
        }}
      >
        <span className="mark" aria-hidden="true">{team.code.toUpperCase()}</span>
        <Badge team={team} />
        <div>
          <p>{team.conference}ern Conference · {team.division}</p>
          <h1>{team.city} {team.name}</h1>
        </div>
      </header>
      {total > 0 && (
        <div className="mix" role="group" aria-label="Show one kind of play">
          <button aria-pressed={only === null} onClick={() => setOnly(null)}>
            All plays <b>{total}</b>
          </button>
          {[...counts].sort((a, b) => b[1] - a[1]).map(([play, count]) => (
            <button key={play} aria-pressed={only === play} onClick={() => setOnly(only === play ? null : play)}>
              {PLAY_NAMES[play] ?? play} <b>{count}</b>
              <i style={{ width: `${(count / total) * 100}%` }} />
            </button>
          ))}
        </div>
      )}
      <ul className="cards">
        {clips.map((game, i) => (
          <li key={game.id} style={order(i)}><Card game={game} team={team} only={only} /></li>
        ))}
      </ul>
      <Defended team={team} examples={examples ?? []} />
      {examples && games.length === 0 && (
        <p className="note">
          No examples yet. Run <code>uv run python scripts/add_example_videos.py</code> to add them.
        </p>
      )}
      {games.length > 0 && clips.length === 0 && (
        <p className="note">No {team.name} plays found in their example videos yet.</p>
      )}
    </>
  );
}

function Card({ game, team, only }: { game: Game; team: Team; only: string | null }) {
  const [live, setLive] = useState(false);
  const plays = game.plays!;
  const featured = plays.find((p) => p.play === only) ?? (only ? undefined : plays[0]);
  const other = BY_CODE.get(game.away === team.code ? game.home! : game.away!);
  const set = game.name.match(/, set (\d+)$/)?.[1];
  const kinds = new Map<string, number>();
  for (const p of plays) kinds.set(p.play, (kinds.get(p.play) ?? 0) + 1);
  const waiting = game.status === "queued" || game.status === "running";
  return (
    <a
      className={`card tilt${only && !featured ? " dim" : ""}`}
      href={`#/${game.id}`}
      onPointerEnter={() => setLive(true)}
      onPointerMove={tilt.onPointerMove}
      onPointerLeave={(e) => {
        setLive(false);
        tilt.onPointerLeave(e);
      }}
      onFocus={() => setLive(true)}
      onBlur={() => setLive(false)}
    >
      <div className="stage">
        {featured ? (
          <>
            <Diagram paths={featured.diagram} />
            {live && (
              <video src={`/api/plays/${featured.id}/clip`} autoPlay muted loop playsInline aria-hidden="true" />
            )}
            <span className="tag">{PLAY_NAMES[featured.play] ?? featured.play}</span>
          </>
        ) : (
          <>
            <Diagram paths={[]} />
            <span className="tag quiet-tag">
              {game.status === "running" ? `Analyzing, ${Math.round(game.progress * 100)}%`
                : game.status === "queued" ? "Waiting to be analyzed"
                : game.status === "failed" ? "Couldn't be analyzed"
                : only ? `No ${(PLAY_NAMES[only] ?? only).toLowerCase()}`
                : "No plays found"}
            </span>
          </>
        )}
      </div>
      <h3>
        {game.away === team.code ? "at" : "vs"} {other ? other.name : game.name}
        {set && <small> clip set {set}</small>}
      </h3>
      <p className="kinds">
        {[...kinds].map(([play, count]) => (
          <span key={play} className={play === only ? "on" : undefined}>
            {PLAY_NAMES[play] ?? play}{count > 1 && ` ×${count}`}
          </span>
        ))}
        {!waiting && plays.length === 0 && <span>Nothing recognized</span>}
      </p>
      <p className="foot">
        <span>{waiting ? "Not ready yet" : `${plural(plays.length, "play")} in ${clock(game.seconds)}`}</span>
        <span className="go">Open</span>
      </p>
    </a>
  );
}

/** How the team defended in its example videos: the plays its opponents ran against it. */
function Defended({ team, examples }: { team: Team; examples: Game[] }) {
  const faced = examples
    .filter((g) => g.team0 && (g.away === team.code || g.home === team.code))
    .flatMap((g) => g.plays!.filter((p) => p.team === (g.team0 === team.code ? 1 : 0)));
  const screens = faced.filter((p) => p.play === "pick_and_roll");
  if (faced.length === 0) return null;
  const bars = (from: typeof faced, kind: "scheme" | "coverage", reads: (string | null)[]) => (
    <ul className="bars">
      {reads.map((read) => {
        const count = from.filter((p) => (p[kind] ?? null) === read).length;
        return (
          <li key={read ?? "unclear"}>
            <span>{readName(read)}</span>
            <i><b style={{ width: `${(count / Math.max(from.length, 1)) * 100}%`, background: READ_COLORS[read ?? "unclear"] }} /></i>
            <strong>{count}</strong>
          </li>
        );
      })}
    </ul>
  );
  return (
    <section className="defended-by">
      <h2>How They Defend <a href={`#/coverages/${encodeURIComponent(team.name)}`}>Watch the clips</a></h2>
      <div className="panels">
        <div className="panel">
          <h3>Man or Zone</h3>
          {bars(faced, "scheme", ["man", "zone", null])}
        </div>
        {screens.length > 0 && (
          <div className="panel">
            <h3>Pick and Roll Coverage</h3>
            {bars(screens, "coverage", ["drop", "switch", "trap", null])}
          </div>
        )}
      </div>
    </section>
  );
}
