import { useEffect, useRef, useState } from "react";
import { uploadVideo, type Game } from "./api";

export function Analyze() {
  return (
    <main className="home analyze">
      <h1>Analyze a video</h1>
      <Upload onDone={(game) => (location.hash = `#/${game.id}`)} />
      <ul className="promises">
        <li>
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg>
          <strong>Gone in 24 hours</strong>
          <span>Your video and its clips are deleted automatically.</span>
        </li>
        <li>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l8 3v6c0 4.5-3.2 7.8-8 9-4.800-1.200-8-4.500-8-9V6z" /><path d="M8.500 12l2.500 2.500 4.500-5" /></svg>
          <strong>Nothing collected</strong>
          <span>No account, no email, no tracking.</span>
        </li>
        <li>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16v12H4zM4 7l3-3h10l3 3M10 11l5 2.500-5 2.500z" /></svg>
          <strong>Your footage only</strong>
          <span>Add videos you have the right to use.</span>
        </li>
      </ul>
      <p className="fine"><a href="#/privacy">Privacy</a> · <a href="#/terms">Terms</a></p>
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
          <svg className="drop-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 16V4M7 9l5-5 5 5M4 16v4h16v-4" /></svg>
          <p className="drop-title">Drop a game video here</p>
          <button className="primary" onClick={() => input.current?.click()}>Choose a video</button>
          <p>Main TV camera view · up to 15 minutes</p>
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
