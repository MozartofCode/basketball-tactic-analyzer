import { useEffect, useRef, useState } from "react";
import { clock, deleteGame, getGame, PLAY_NAMES, PLAY_NOTES, uploadLive, type Play } from "./api";
import { Diagram } from "./Diagram";
import { Player } from "./Player";
import "./live.css";

const LENGTH = 30; // seconds in each recording that is sent to be analyzed
const EVERY = 20; // a new recording starts this often; they overlap so no play is cut in half
const SHORTEST = 8; // a shorter recording, left over when sharing stops, is not worth analyzing
const BEHIND = 4; // with this many recordings waiting, new ones are skipped until the app catches up
const KINDS = ["video/webm;codecs=h264", "video/webm;codecs=vp8", "video/webm", "video/mp4"];

/** A play, with the time it started counted from when watching began. */
type Found = Play & { at: number };

/** Newest first. The same play seen twice, as it is where two recordings overlap, is kept once. */
function merge(old: Found[], found: Found[]): Found[] {
  const all = [...old];
  for (const p of found) {
    if (!all.some((o) => o.play === p.play && Math.abs(o.at - p.at) < 5)) all.unshift(p);
  }
  return all;
}

/**
 * Follows a game that is playing in another tab. The browser shares the tab's picture, the page
 * records it in short overlapping pieces, and each piece goes through the same analysis as an
 * uploaded video. So plays arrive a little after they happen, not at the same instant.
 */
export function Live() {
  const can = typeof navigator.mediaDevices?.getDisplayMedia === "function" && typeof MediaRecorder !== "undefined";
  const [on, setOn] = useState(false);
  const [plays, setPlays] = useState<Found[]>([]);
  const [chosen, setChosen] = useState<Found | null>(null);
  const [waiting, setWaiting] = useState(0);
  const [checked, setChecked] = useState(0);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState("");
  const shared = useRef<MediaStream | null>(null);
  const stop = useRef<() => void>(undefined);
  const here = useRef(true);

  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false;
      stop.current?.();
    };
  }, []);

  useEffect(() => {
    document.title = "Live Analysis | Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, []);

  async function start() {
    setError("");
    let media: MediaStream;
    try {
      media = await navigator.mediaDevices.getDisplayMedia({
        video: { frameRate: 30, width: { max: 1920 }, height: { max: 1080 } },
        audio: false,
      });
    } catch (e) {
      // NotAllowedError is the person closing the browser's picker, which needs no message.
      if ((e as Error).name !== "NotAllowedError") setError("The browser couldn't share that tab. Try again, or choose another one.");
      return;
    }
    if (!here.current) return media.getTracks().forEach((t) => t.stop());

    const kind = KINDS.find((k) => MediaRecorder.isTypeSupported(k));
    const began = performance.now();
    const since = () => (performance.now() - began) / 1000;
    const recorders = new Set<MediaRecorder>();
    let queued = 0;

    async function check(recording: Blob, from: number) {
      setWaiting(++queued);
      try {
        let game = await uploadLive(recording, `Live ${clock(from)}.${recording.type.includes("mp4") ? "mp4" : "webm"}`);
        while (game.status === "queued" || game.status === "running") {
          await new Promise((done) => setTimeout(done, 1000));
          if (!here.current) return;
          game = await getGame(game.id);
        }
        const found = (game.plays ?? []).map((p) => ({ ...p, at: from + p.start }));
        if (found.length === 0) deleteGame(game.id).catch(() => {}); // nothing to watch, so free the space
        if (!here.current) return;
        setPlays((old) => merge(old, found));
        setChecked((n) => n + 1);
        setError("");
      } catch (e) {
        if (here.current) setError((e as Error).message);
      } finally {
        queued--;
        if (here.current) setWaiting(queued);
      }
    }

    function record() {
      if (queued >= BEHIND) return;
      const from = since();
      const recorder = new MediaRecorder(media, { mimeType: kind, videoBitsPerSecond: 6_000_000 });
      const parts: Blob[] = [];
      recorder.ondataavailable = (e) => e.data.size && parts.push(e.data);
      recorder.onstop = () => {
        recorders.delete(recorder);
        if (here.current && since() - from >= SHORTEST && parts.length) {
          check(new Blob(parts, { type: recorder.mimeType }), from);
        }
      };
      recorders.add(recorder);
      recorder.start();
      setTimeout(() => recorder.state === "recording" && recorder.stop(), LENGTH * 1000);
    }

    const again = setInterval(record, EVERY * 1000);
    const tick = setInterval(() => setSeconds(since()), 1000);
    stop.current = () => {
      stop.current = undefined;
      clearInterval(again);
      clearInterval(tick);
      recorders.forEach((r) => r.state === "recording" && r.stop());
      media.getTracks().forEach((t) => t.stop());
      shared.current = null;
      if (here.current) setOn(false);
    };
    // The browser's own "Stop sharing" button ends the track.
    media.getVideoTracks()[0].addEventListener("ended", () => stop.current?.());

    shared.current = media;
    setPlays([]);
    setChosen(null);
    setChecked(0);
    setSeconds(0);
    setOn(true);
    record();
  }

  if (!on && plays.length === 0 && waiting === 0) {
    return (
      <main className="home live-intro">
        <h1>Live Analysis</h1>
        <p className="lead">
          Put a game on in another tab and Hoop Lens follows along. Each play shows up less than a
          minute after it happens, as a clip with the players boxed and the play drawn.
        </p>
        {can ? (
          <button className="primary big" onClick={start}>
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M2 4h16v10H2zM7 17h6M10 14v3" /></svg>
            Choose the game's tab
          </button>
        ) : (
          <p className="error" role="alert">
            Live analysis needs a browser that can share a tab: Chrome, Edge, Firefox or Safari on a computer.
          </p>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        <ol className="steps">
          <li>
            <h3>Open the Game</h3>
            <p>In another tab, with the video as large as it goes.</p>
          </li>
          <li>
            <h3>Share That Tab</h3>
            <p>Your browser asks which one. Nothing leaves this computer.</p>
          </li>
          <li>
            <h3>Plays Come In</h3>
            <p>Each one lands here while the game carries on.</p>
          </li>
        </ol>
        <p className="fine">
          Works best on the main sideline camera. Some streaming services block sharing, and the
          picture arrives black: those games can't be followed.
        </p>
      </main>
    );
  }

  const status = !on
    ? waiting > 0 ? "Finishing the last check" : "Sharing has stopped"
    : waiting >= BEHIND ? "This computer is falling behind, so parts of the game are skipped"
    : checked === 0 ? "The first plays can take about a minute"
    : waiting > 0 ? `Checking the last ${LENGTH} seconds`
    : "Watching the game";

  return (
    <main className="playbook live">
      <div className="viewer">
        <div className="live-bar">
          <span className={`pill${on ? " on" : ""}`}><i aria-hidden="true" />{on ? "Live" : "Ended"}</span>
          <span className="time">{clock(seconds)}</span>
          <span className="status" role="status">{status}</span>
          {on ? (
            <button className="second" onClick={() => stop.current?.()}>Stop</button>
          ) : (
            <button className="primary" onClick={start}>Watch again</button>
          )}
        </div>
        {chosen ? (
          <Player clip={chosen.id} src={`/api/plays/${chosen.id}/clip`} controls muted playsInline autoPlay loop preload="auto" />
        ) : on ? (
          <video
            ref={(el) => {
              if (el && el.srcObject !== shared.current) el.srcObject = shared.current;
            }}
            autoPlay
            muted
            playsInline
            aria-label="The tab you are sharing"
          />
        ) : (
          <p className="screen-off">{plays.length > 0 ? "Choose a play to watch it again." : "No plays were found this time."}</p>
        )}
        <div className="now">
          <h2>{chosen ? (PLAY_NAMES[chosen.play] ?? chosen.play) : on ? "The Game, as Shared" : "Session Over"}</h2>
          {chosen && <p>{PLAY_NOTES[chosen.play]}</p>}
          {chosen && on && (
            <p className="share"><button className="second" onClick={() => setChosen(null)}>Back to the live picture</button></p>
          )}
        </div>
        {error && <p className="error" role="alert">{error}</p>}
      </div>
      <section className="group" aria-label="Plays found so far">
        <h3>
          Plays <span>{plays.length === 0 ? "none yet" : `${plays.length} found`}</span>
        </h3>
        {plays.length === 0 ? (
          <p className="fine">
            Plays appear here, newest first. Replays, close-ups and ad breaks are skipped.
          </p>
        ) : (
          <ul className="feed" aria-live="polite">
            {plays.map((p) => (
              <li key={p.id}>
                <button
                  className="clip"
                  aria-pressed={p === chosen}
                  aria-label={`Watch ${PLAY_NAMES[p.play] ?? p.play} from ${clock(p.at)}`}
                  onClick={() => setChosen(p)}
                >
                  <Diagram paths={p.diagram} />
                  <b>{PLAY_NAMES[p.play] ?? p.play}</b>
                  <span>{clock(p.at)}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
