import { useEffect, useRef, useState } from "react";
import { analyzeOnline, ApiError, clipUrl, clock, forgetVideo, getGame, ONLINE, PLAY_NAMES, sharePlay, type Game, type Play } from "./api";
import { readName } from "./Clips";
import { Diagram } from "./Diagram";
import { NotFound } from "./NotFound";
import { Player } from "./Player";

export function GamePage({ id }: { id: string }) {
  const [game, setGame] = useState<Game | null>(null);
  const [error, setError] = useState("");
  const [gone, setGone] = useState(false);
  const waiting = !gone && (!game || game.status === "queued" || game.status === "running");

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
        (e: Error) => {
          if (!current) return;
          if (e instanceof ApiError && e.status === 404) {
            forgetVideo(id);
            setGone(true); // asking again every second would never bring it back
          } else setError(e.message);
        },
      );
    load();
    if (ONLINE) return () => void (current = false); // the page runs the analysis itself, below
    const timer = setInterval(load, 1000);
    return () => {
      current = false;
      clearInterval(timer);
    };
  }, [id, waiting]);

  const unfinished = ONLINE && !!game && waiting;
  useEffect(() => {
    if (!unfinished) return;
    const stop = new AbortController();
    const show = (progress: number) => setGame((g) => g && { ...g, status: "running", progress });
    analyzeOnline(id, show, stop.signal)
      .then(() => getGame(id))
      .then(
        (g) => !stop.signal.aborted && setGame(g),
        (e: Error) => {
          if (stop.signal.aborted) return;
          if (e instanceof ApiError && e.status === 404) setGone(true);
          else setError(e.message);
        },
      );
    return () => stop.abort();
  }, [id, unfinished]);

  useEffect(() => {
    document.title = game ? `${game.name} | Hoop Lens` : "Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, [game]);

  if (gone) return <NotFound video />;
  if (!game) return <main className="narrow">{error && <p className="error" role="alert">{error}</p>}</main>;
  if (game.status === "done" && game.plays!.length > 0) {
    return <Playbook game={game} />;
  }
  if (waiting) return <Loading game={game} error={error} />;
  return (
    <main className="narrow">
      <h1>{game.name}</h1>
      {game.status === "failed" && <p className="error" role="alert">{game.error}</p>}
      {game.status === "done" && (
        <p>
          No plays were recognized. The app needs at least three seconds of half-court offense
          filmed from the main sideline camera, without close-ups or replays.
        </p>
      )}
      {!waiting && <a className="primary" href="#/analyze">Try another video</a>}
      {error && <p className="error" role="alert">{error}</p>}
    </main>
  );
}

const STEPS = [
  "Finding camera cuts",
  "Tracking all ten players",
  "Mapping the court",
  "Working out who has the ball",
  "Telling the teams apart",
  "Spotting screens and handoffs",
  "Cutting the clips",
  "Drawing the plays",
];
const AROUND = 2 * Math.PI * 52;

/** The wait while a video is analyzed: a ring that fills, and a line that names what the app does. */
function Loading({ game, error }: { game: Game; error: string }) {
  const [step, setStep] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setStep((n) => (n + 1) % STEPS.length), 2500);
    return () => clearInterval(timer);
  }, []);
  const share = game.status === "queued" ? 0 : Math.min(Math.max(game.progress, 0), 1);
  return (
    <main className="loading">
      <div
        className="ring"
        role="progressbar"
        aria-label={`Analyzing ${game.name}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(share * 100)}
        aria-valuetext={game.status === "queued" ? "Waiting to start" : game.stage || "Starting"}
      >
        <svg viewBox="0 0 120 120" aria-hidden="true">
          <circle className="track" cx="60" cy="60" r="52" />
          <circle className="fill" cx="60" cy="60" r="52" strokeDasharray={AROUND} strokeDashoffset={AROUND * (1 - share)} />
          <g className="orbit"><circle cx="60" cy="8" r="3.2" /></g>
        </svg>
        <b>{Math.round(share * 100)}<small>%</small></b>
      </div>
      <p className="step" key={step} aria-hidden="true">{STEPS[step]}</p>
      <h1>{game.name}</h1>
      {ONLINE && !error && (
        <p className="note">This takes about 15 minutes for a 40-second video. Keep this page open.</p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </main>
  );
}

function Playbook({ game }: { game: Game }) {
  const plays = game.plays!;
  const [chosen, setChosen] = useState<Play>(plays[0]);
  const [started, setStarted] = useState(false);
  const viewer = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const names = [game.team_a, game.team_b];

  const groups = new Map<string, Play[]>();
  for (const p of plays) {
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
        <Player
          clip={chosen.id}
          ref={video}
          src={clipUrl(chosen)}
          controls
          muted
          playsInline
          autoPlay={started}
          preload="auto"
        />
        <div className="now" aria-live="polite">
          <h2>{PLAY_NAMES[chosen.play] ?? chosen.play}</h2>
          {(chosen.scheme || chosen.coverage) && (
            <p className="defended">
              Defended{chosen.scheme === "man" ? " man to man" : chosen.scheme === "zone" ? " with a zone" : ""}
              {chosen.coverage === "stay" ? ", no switch" : chosen.coverage && `${chosen.scheme === "zone" ? " and" : " with"} a ${chosen.coverage}`}
            </p>
          )}
          <Share key={chosen.id} play={chosen} game={game.id} />
        </div>
      </div>
      <div className="teams">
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
                    aria-label={`Watch ${PLAY_NAMES[play]} by ${names[p.team]} at ${clock(p.start)}`}
                    onClick={() => watch(p)}
                  >
                    <Diagram paths={p.diagram} />
                    <i className={`bg-${p.team}`} />
                    {clock(p.start)}
                    {(p.coverage || p.scheme === "zone") && <small className="read">{readName(p.coverage ?? p.scheme!)}</small>}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </main>
  );
}

/** Opens the play's card: its drawing in motion, without the footage, on a link to pass on. */
function Share({ play, game }: { play: Play; game: string }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  function share() {
    setBusy(true);
    sharePlay(play).then(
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
      <a className="second" href={`#/report/${game}`}>Open the coach report</a>
      {error && <span className="error" role="alert"> {error}</span>}
    </p>
  );
}

