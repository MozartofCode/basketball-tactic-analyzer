import { useCallback, useEffect, useRef, useState } from "react";
import { clock, deleteGame, getGame, PLAY_NAMES, PLAY_NOTES, spotPlayers, uploadLive, type Play, type Spotted } from "./api";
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

const LOOK_EVERY = 60; // milliseconds, at least, between pictures sent to have their players found
const LOOK_WIDTH = 960; // pictures are shrunk to this many pixels across
const DELAY = 250; // the picture is shown this many milliseconds late, so its boxes are ready in time
const STALE = 350; // boxes found further than this from the picture on show are not drawn on it

function box(pen: CanvasRenderingContext2D, seen: Spotted) {
  const [w, h] = [pen.canvas.width, pen.canvas.height];
  pen.lineWidth = Math.max(2, w / 400);
  pen.lineJoin = "round";
  pen.shadowColor = "rgb(0 0 0 / 0.6)";
  pen.shadowBlur = 4;
  seen.players.forEach(([x1, y1, x2, y2], i) => {
    pen.strokeStyle = i === seen.handler ? "#ffd21f" : "#fff";
    pen.strokeRect(x1 * w, y1 * h, (x2 - x1) * w, (y2 - y1) * h);
  });
  if (seen.ball) {
    const [x1, y1, x2, y2] = seen.ball;
    pen.strokeStyle = "#ff8a1f";
    pen.beginPath();
    pen.arc(((x1 + x2) / 2) * w, ((y1 + y2) / 2) * h, Math.max(((x2 - x1) * w) / 2, 6), 0, 2 * Math.PI);
    pen.stroke();
  }
  pen.shadowBlur = 0;
}

/**
 * The shared tab, with a box drawn around each player. Several times a second a picture goes to
 * the app's server, which answers with where the players are. Finding them takes a moment, so
 * the tab is shown a quarter of a second late: by then the boxes for each picture have arrived,
 * and they sit on the players instead of trailing them. `onSeen` hears each answer.
 */
function Screen({ stream, onSeen }: { stream: MediaStream; onSeen: (seen: Spotted | null) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const shown = useRef<HTMLCanvasElement>(null);
  const [shape, setShape] = useState("16 / 9");

  useEffect(() => {
    const [source, canvas] = [video.current!, shown.current!];
    const pen = canvas.getContext("2d")!;
    const small = document.createElement("canvas");
    const reader = small.getContext("2d", { willReadFrequently: true })!;
    const frames: { at: number; image: ImageBitmap }[] = []; // oldest first
    let looks: { at: number; seen: Spotted }[] = [];
    let going = true;
    let next = 0;
    let kept = 0;
    source.srcObject = stream;

    function paint() {
      if (!going) return;
      next = requestAnimationFrame(paint);
      if (!source.videoWidth) return;
      const now = performance.now();
      const w = Math.min(LOOK_WIDTH, source.videoWidth);
      const h = Math.round((w * source.videoHeight) / source.videoWidth);
      if (now - kept >= 30) {
        kept = now;
        createImageBitmap(source, { resizeWidth: w, resizeHeight: h }).then(
          (image) => (going ? frames.push({ at: now, image }) : image.close()),
          () => {},
        );
      }
      while (frames.length > 1 && frames[1].at <= now - DELAY) frames.shift()!.image.close();
      const due = frames[0];
      if (!due || due.at > now - DELAY) return;
      if (canvas.width !== w || canvas.height !== h) [canvas.width, canvas.height] = [w, h];
      pen.drawImage(due.image, 0, 0, w, h);
      const near = looks.reduce<(typeof looks)[0] | null>(
        (best, look) => (!best || Math.abs(look.at - due.at) < Math.abs(best.at - due.at) ? look : best),
        null,
      );
      if (near && Math.abs(near.at - due.at) < STALE) box(pen, near.seen);
    }

    async function look() {
      while (going) {
        const began = performance.now();
        const newest = frames[frames.length - 1];
        if (newest && !document.hidden) {
          [small.width, small.height] = [newest.image.width, newest.image.height];
          reader.drawImage(newest.image, 0, 0);
          const sent = await new Promise<Blob | null>((done) => small.toBlob(done, "image/jpeg", 0.7));
          const seen = sent && (await spotPlayers(sent).catch(() => undefined));
          if (!going) return;
          if (seen === undefined) {
            onSeen(null); // the server can't look right now, so ask less often
            await new Promise((done) => setTimeout(done, 3000));
          } else if (seen) {
            looks = [...looks.filter((l) => l.at > newest.at - 2000), { at: newest.at, seen }];
            onSeen(seen);
          }
        }
        await new Promise((done) => setTimeout(done, Math.max(0, LOOK_EVERY - (performance.now() - began))));
      }
    }

    paint();
    look();
    return () => {
      going = false;
      cancelAnimationFrame(next);
      frames.forEach((f) => f.image.close());
    };
  }, [stream, onSeen]);

  return (
    <div className="live-screen" style={{ aspectRatio: shape }}>
      <video
        ref={video}
        autoPlay
        muted
        playsInline
        aria-hidden="true"
        onResize={(e) => setShape(`${e.currentTarget.videoWidth} / ${e.currentTarget.videoHeight}`)}
      />
      <canvas ref={shown} role="img" aria-label="The tab you are sharing, with a box around each player" />
    </div>
  );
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
  const [view, setView] = useState("");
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

  /** Says in words what the app sees in the live picture, so a quiet feed is never a mystery. */
  const sees = useCallback((seen: Spotted | null) => {
    setView(
      !seen ? ""
      : seen.players.length === 0 ? "No players in view"
      : `${seen.players.length} ${seen.players.length === 1 ? "player" : "players"} in view${seen.court ? "" : ", court not in view"}`,
    );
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
          Put a game on in another tab and Hoop Lens follows along. Players are boxed as you
          watch, and each play shows up less than a minute after it happens, as its own clip.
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
        ) : on && shared.current ? (
          <Screen stream={shared.current} onSeen={sees} />
        ) : (
          <p className="screen-off">{plays.length > 0 ? "Choose a play to watch it again." : "No plays were found this time."}</p>
        )}
        <div className="now">
          <h2>{chosen ? (PLAY_NAMES[chosen.play] ?? chosen.play) : on ? "The Game, Live" : "Session Over"}</h2>
          {chosen ? <p>{PLAY_NOTES[chosen.play]}</p> : on && <p className="view">{view || "Looking for players"}</p>}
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
            {checked === 0
              ? "Plays appear here, newest first. Replays, close-ups and ad breaks are skipped."
              : `Checked ${clock(checked * EVERY + LENGTH - EVERY)} of the game and found no play yet. A play needs a few seconds ` +
                "of half-court offense in one unbroken shot, so highlight reels that cut every few seconds rarely show one."}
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
