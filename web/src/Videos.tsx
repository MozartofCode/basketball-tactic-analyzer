import { useEffect, useRef, useState } from "react";
import { uploadVideo, type Game } from "./api";

export function Analyze() {
  return (
    <main className="home">
      <h1>Analyze a video</h1>
      <p className="lead">Add a game video. The app finds the plays and cuts a clip of each one.</p>
      <Upload onDone={(game) => (location.hash = `#/${game.id}`)} />
      <p className="note empty">
        Only add videos you have the right to use. Yours is deleted automatically after 24 hours.
        See <a href="#/privacy">Privacy</a> and <a href="#/terms">Terms</a>.
      </p>
      <p className="note">
        No video to hand? <a href="#/teams">Browse the team examples</a> to see what you get.
      </p>
    </main>
  );
}

export function Upload({ test = false, onDone }: { test?: boolean; onDone: (game: Game) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const cancel = useRef<() => void>(undefined);
  const [share, setShare] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [over, setOver] = useState(false);
  useEffect(() => () => cancel.current?.(), []);

  async function send(file: File | undefined) {
    if (!file || share !== null) return;
    setError("");
    setShare(0);
    const upload = uploadVideo(file, test, setShare);
    cancel.current = upload.cancel;
    try {
      const game = await upload.done;
      cancel.current = undefined;
      setShare(null);
      onDone(game);
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError((e as Error).message);
      setShare(null);
    }
  }

  return (
    <div
      className={`drop${over ? " over" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        send(e.dataTransfer.files[0]);
      }}
    >
      <svg className="drop-court" viewBox="0 0 94 50" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <path d="M0 17H19V33H0M19 19a6 6 0 0 1 0 12M0 3H14A23.75 23.75 0 0 1 14 47H0M94 17H75V33H94M75 19a6 6 0 0 0 0 12M94 3H80A23.75 23.75 0 0 0 80 47H94M47 0V50" />
        <circle cx="47" cy="25" r="6" />
      </svg>
      {share === null ? (
        <>
          <button className="primary" onClick={() => input.current?.click()}>Choose a video</button>
          <p>Main TV camera view, up to 15 minutes</p>
        </>
      ) : (
        <>
          <Progress label="Uploading" share={share} />
          <button className="quiet" onClick={() => cancel.current?.()}>Cancel upload</button>
        </>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <input
        ref={input}
        type="file"
        accept=".mp4,.mov,.m4v,.mkv,.webm"
        hidden
        onChange={(e) => {
          send(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
    </div>
  );
}

export function Progress({ label, share }: { label: string; share: number }) {
  const percent = Math.round(share * 100);
  return (
    <div className="progress">
      <span id="progress-label">{label}</span>
      <span>{percent}%</span>
      <div role="progressbar" aria-labelledby="progress-label" aria-valuenow={percent}>
        <div style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}
