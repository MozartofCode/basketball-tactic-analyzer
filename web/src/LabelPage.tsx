import { Jersey } from "./Jersey";
import { Player } from "./Player";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  addLabel, clock, deleteLabel, finishLabels, getGame, getTraining, PLAY_NAMES,
  type Game, type Verdict,
} from "./api";

/** Single moments are marked once; the model's events run from 1 s before to 2 s after them. */
const PLAYS = [
  { play: "pick_and_roll", key: "p", moment: true, when: "Mark when the screener blocks the ball handler's defender." },
  { play: "handoff", key: "h", moment: true, when: "Mark when the ball goes from hand to hand." },
  { play: "isolation", key: "i", moment: false, when: "Mark the start and the end of one player attacking a defender alone." },
  { play: "post_up", key: "o", moment: false, when: "Mark the start and the end of a player with the ball backing in near the basket." },
  { play: "off_ball_screen", key: "s", moment: true, when: "Mark when a teammate without the ball runs past the screen." },
];
const SPEEDS = [0.25, 0.5, 1];
/** Kept from one video to the next. */
let lastSpeed = 1;
const precise = (t: number) => `${clock(t)}.${Math.floor((t % 1) * 10)}`;

export function LabelPage({ id }: { id: string }) {
  const [game, setGame] = useState<Game | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    getGame(id).then(setGame, (e: Error) => setError(e.message));
  }, [id]);
  useEffect(() => {
    document.title = game ? `Label ${game.name} | Hoop Lens` : "Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, [game?.name]);
  if (!game) return <main className="narrow">{error && <p className="error" role="alert">{error}</p>}</main>;
  if (game.train) return <Labeling game={game} onChange={setGame} />;
  if (!game.test || game.status !== "done") {
    return (
      <main className="narrow">
        <h1>{game.name}</h1>
        <p>{game.test ? "This video hasn't been analyzed yet." : "This video isn't part of the accuracy test."}</p>
        <a className="primary" href="#/accuracy">Back to accuracy</a>
      </main>
    );
  }
  return game.labeled ? <Review game={game} /> : <Labeling game={game} onChange={setGame} />;
}

function Labeling({ game, onChange }: { game: Game; onChange: (game: Game) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [team, setTeam] = useState<0 | 1>(0);
  const [unsure, setUnsure] = useState(false);
  const [speed, setSpeed] = useState(lastSpeed);
  const [open, setOpen] = useState<{ play: string; start: number } | null>(null);
  const [now, setNow] = useState(0);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const labels = game.labels!;
  const names = [game.team_a, game.team_b];
  const training = game.train === 1;

  const attempt = useCallback(async (work: () => Promise<void>) => {
    try {
      await work();
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  function mark(index: number) {
    const { play, moment } = PLAYS[index];
    const at = video.current!.currentTime;
    let span: [number, number];
    if (moment) {
      span = [Math.max(0, at - 1), Math.min(game.seconds, at + 2)];
    } else if (open?.play !== play) {
      setOpen({ play, start: at });
      setStatus(`${PLAY_NAMES[play]} started at ${precise(at)}. Mark it again when it ends.`);
      return;
    } else if (at <= open.start) {
      setError("The end has to come after the start. Move forward and mark it again.");
      return;
    } else {
      span = [open.start, at];
    }
    attempt(async () => {
      const saved = await addLabel(game.id, { play, team, start: span[0], end: span[1], unsure });
      onChange({ ...game, labels: saved });
      if (!moment) setOpen(null);
      setUnsure(false);
      setStatus(`${PLAY_NAMES[play]} marked at ${precise(moment ? at : span[0])}.`);
    });
  }

  const remove = (label: number) =>
    attempt(async () => {
      await deleteLabel(label);
      onChange({ ...game, labels: labels.filter((x) => x.id !== label) });
      setStatus("Label removed.");
    });

  function finish() {
    if (training) {
      attempt(async () => {
        await finishLabels(game.id);
        const { games } = await getTraining();
        const next = games.find((g) => !g.labeled);
        location.hash = next ? `#/label/${next.id}` : "#/training";
      });
      return;
    }
    const count = labels.length === 1 ? "1 play" : `${labels.length} plays`;
    if (!confirm(`Finish with ${count} marked? You'll see what the app found, and the labels can't be changed after that.`)) return;
    attempt(async () => onChange(await finishLabels(game.id)));
  }

  const keys = useRef<(e: KeyboardEvent) => void>(undefined);
  keys.current = (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || (e.target as HTMLElement).tagName === "INPUT") return;
    const v = video.current!;
    // A focused button keeps its own Space key, so keyboard users can still press it.
    const onButton = ["BUTTON", "A", "SUMMARY"].includes((e.target as HTMLElement).tagName);
    const jump = (by: number) => {
      v.currentTime = Math.min(game.seconds, Math.max(0, v.currentTime + by));
    };
    const actions: Record<string, () => void> = {
      ArrowLeft: () => jump(-1),
      ArrowRight: () => jump(1),
      ",": () => (v.pause(), jump(-1 / 30)),
      ".": () => (v.pause(), jump(1 / 30)),
      u: () => setUnsure(!unsure),
      Escape: () => {
        if (open) setStatus(`${PLAY_NAMES[open.play]} cancelled.`);
        setOpen(null);
      },
    };
    if (!training) actions.t = () => setTeam(team === 0 ? 1 : 0);
    if (!onButton) actions[" "] = () => void (v.paused ? v.play() : v.pause());
    const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    const index = PLAYS.findIndex((p, i) => key === p.key || key === String(i + 1));
    if (index >= 0 && !e.repeat) actions[key] = () => mark(index);
    if (!actions[key]) return;
    e.preventDefault();
    e.stopPropagation(); // the video element would act on Space and the arrows as well
    actions[key]();
  };
  useEffect(() => {
    const listen = (e: KeyboardEvent) => keys.current!(e);
    addEventListener("keydown", listen, true);
    return () => removeEventListener("keydown", listen, true);
  }, []);

  /** After a mouse click, let go of the button so Space goes back to playing the video. */
  const release = (e: React.MouseEvent<HTMLButtonElement>) => e.detail > 0 && e.currentTarget.blur();
  const seek = (time: number) => (video.current!.currentTime = time);

  return (
    <main className="playbook">
      <div className="viewer">
        <h1>{game.name}</h1>
        <Player
          ref={video}
          src={`/api/games/${game.id}/video`}
          controls
          muted
          playsInline
          preload="auto"
          onLoadedMetadata={(e) => (e.currentTarget.playbackRate = speed)}
          onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)}
          onError={() => setError("This video can't be played here. Delete it, export it as MP4 and add it again.")}
        />
        <div className="timeline" role="group" aria-label="Your labels">
          <div className="lane">
            {labels.map((x) => (
              <button
                key={x.id}
                className={`tick ${training ? "bg-ink" : `bg-${x.team}`}`}
                style={place(x, game.seconds)}
                aria-label={`Go to ${PLAY_NAMES[x.play]} at ${clock(x.start)}`}
                title={PLAY_NAMES[x.play]}
                onClick={(e) => (release(e), seek(x.start))}
              />
            ))}
            <i style={{ left: `${(now / game.seconds) * 100}%` }} />
          </div>
          <div className="ends"><span>{precise(now)}</span><span>{clock(game.seconds)}</span></div>
        </div>
        <p aria-live="polite" className="status">{status}</p>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="speeds" role="group" aria-label="Playback speed">
          {SPEEDS.map((s) => (
            <button
              key={s}
              aria-pressed={s === speed}
              onClick={(e) => {
                release(e);
                setSpeed(s);
                lastSpeed = s;
                video.current!.playbackRate = s;
              }}
            >
              {s === 1 ? "Normal speed" : `${s}x`}
            </button>
          ))}
        </div>
        <p className="keys">
          <kbd>Space</kbd> play or pause <kbd>←</kbd> <kbd>→</kbd> one second <kbd>,</kbd> <kbd>.</kbd> one
          frame {!training && <><kbd>T</kbd> switch team </>}<kbd>U</kbd> not sure
        </p>
      </div>
      <div className="marking">
        {!training && <section>
          <h2>Which Team Has the Ball?</h2>
          <div className="sides">
            {([0, 1] as const).map((side) => (
              <button key={side} aria-pressed={team === side} onClick={(e) => (release(e), setTeam(side))}>
                <Jersey game={game.id} side={side} />
                <span className={`team-${side}`}>{names[side]}</span>
              </button>
            ))}
          </div>
        </section>}
        <section>
          <h2>What Did They Run?</h2>
          <ul className="marks">
            {PLAYS.map((p, i) => (
              <li key={p.play}>
                <button aria-pressed={open?.play === p.play} onClick={(e) => (release(e), mark(i))}>
                  <kbd>{p.key.toUpperCase()}</kbd>
                  <strong>{open?.play === p.play ? `End ${PLAY_NAMES[p.play].toLowerCase()}` : PLAY_NAMES[p.play]}</strong>
                  <span>{p.when}</span>
                </button>
              </li>
            ))}
          </ul>
          <label className="check">
            <input type="checkbox" checked={unsure} onChange={(e) => (setUnsure(e.target.checked), e.target.blur())} />
            I'm not sure about the next one {training ? "(the model will skip it)" : "(it won't count for or against the app)"}
          </label>
        </section>
        <section>
          <h2>{labels.length === 1 ? "1 play marked" : `${labels.length} plays marked`}</h2>
          <ul className="games">
            {labels.map((x) => (
              <li key={x.id}>
                <button className="row link" onClick={(e) => (release(e), seek(x.start))}>
                  <strong>{PLAY_NAMES[x.play]}{x.unsure ? " (not sure)" : ""}</strong>
                  <span>{!training && <b className={`team-${x.team}`}>{names[x.team]}</b>} at {clock(x.start)}</span>
                </button>
                <button className="quiet" onClick={(e) => (release(e), remove(x.id))} aria-label={`Remove ${PLAY_NAMES[x.play]} at ${clock(x.start)}`}>
                  Remove
                </button>
              </li>
            ))}
          </ul>
          <button className="primary" disabled={open !== null} onClick={finish}>{training ? (labels.length ? "Done, next video" : "No plays here, next video") : "Finish and compare"}</button>
          {training && <p><a href="#/training">Back to the list</a></p>}
          {open && <p>Mark the end of the {PLAY_NAMES[open.play].toLowerCase()} first, or press Esc to cancel it.</p>}
        </section>
      </div>
    </main>
  );
}

const place = (x: { start: number; end: number }, seconds: number) => ({
  left: `${(x.start / seconds) * 100}%`,
  width: `${((x.end - x.start) / seconds) * 100}%`,
});

const VERDICTS = [
  ["found", "Found", "The app and you agree."],
  ["missed", "Missed", "You marked these, but the app didn't report them."],
  ["false", "Wrongly reported", "The app reported these, but you didn't mark them."],
  ["unsure", "Not counted", "You weren't sure about these."],
] as const;

function Review({ game }: { game: Game }) {
  const video = useRef<HTMLVideoElement>(null);
  const [chosen, setChosen] = useState<Verdict | null>(null);
  const names = [game.team_a, game.team_b];
  const rows = game.review!;
  function watch(row: Verdict) {
    setChosen(row);
    video.current!.currentTime = Math.max(0, row.start - 1);
    video.current!.play().catch(() => {});
  }
  return (
    <main className="playbook">
      <div className="viewer">
        <h1>{game.name}</h1>
        <Player
          ref={video}
          src={`/api/games/${game.id}/video`}
          controls
          muted
          playsInline
          preload="auto"
          onTimeUpdate={(e) => {
            if (chosen && e.currentTarget.currentTime > chosen.end + 1) {
              e.currentTarget.pause();
              setChosen(null);
            }
          }}
        />
      </div>
      <div className="marking">
        {rows.length === 0 && <p>You marked no plays and the app reported none.</p>}
        {VERDICTS.map(([verdict, title, meaning]) => {
          const mine = rows.filter((r) => r.verdict === verdict);
          if (mine.length === 0) return null;
          return (
            <section key={verdict}>
              <h2>{title}: {mine.length}</h2>
              <p>{meaning}</p>
              <ul className="games">
                {mine.map((r, i) => (
                  <li key={i}>
                    <button className="row link" onClick={() => watch(r)}>
                      <strong>{PLAY_NAMES[r.play]}</strong>
                      <span>
                        <b className={`team-${r.team}`}>{names[r.team]}</b> at {clock(r.start)}
                        {r.team_right === false && ", but the app named the other team"}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
        <a className="primary" href="#/accuracy">Back to accuracy</a>
      </div>
    </main>
  );
}
