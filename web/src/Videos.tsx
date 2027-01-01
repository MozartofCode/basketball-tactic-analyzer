import { useEffect, useRef, useState } from "react";
import { uploadVideo, type Game } from "./api";

export function Analyze() {
  return (
    <main className="home analyze">
      <h1>Analyze a Video</h1>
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
    </main>
  );
}

const MAX_MINUTES = 15;

/** How long a video file is, in seconds; 0 when the browser can't tell, and the server checks instead. */
function length(file: File): Promise<number> {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    const url = URL.createObjectURL(file);
    const done = (seconds: number) => {
      URL.revokeObjectURL(url);
      resolve(Number.isFinite(seconds) ? seconds : 0);
    };
    video.preload = "metadata";
    video.onloadedmetadata = () => done(video.duration);
    video.onerror = () => done(0);
    setTimeout(() => done(0), 4000);
    video.src = url;
  });
}

export function Upload({ test = false, onDone }: { test?: boolean; onDone: (game: Game) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const cancel = useRef<() => void>(undefined);
  const [share, setShare] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [over, setOver] = useState(false);
  useEffect(() => () => cancel.current?.(), []);
  useEffect(() => {
    if (!error) return;
    const timer = setTimeout(() => setError(""), 8000);
    return () => clearTimeout(timer);
  }, [error]);

  async function send(file: File | undefined) {
    if (!file || share !== null) return;
    setError("");
    if ((await length(file)) > MAX_MINUTES * 60) {
      setError(`This video is longer than ${MAX_MINUTES} minutes. Trim it and try again.`);
      return;
    }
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
      className={`drop${over ? " over" : ""}${error ? " bad" : ""}`}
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
          <button className="drop-title" aria-label="Choose a video to analyze" onClick={() => input.current?.click()}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M7 18a4.500 4.500 0 0 1-.500-8.970A6 6 0 0 1 18 10.500 3.750 3.750 0 0 1 17.500 18M12 20v-8M8.750 14.750L12 11.500l3.250 3.250" />
            </svg>
          </button>
        </>
      ) : (
        <>
          <Progress label="Uploading" share={share} />
          <button className="quiet" onClick={() => cancel.current?.()}>Cancel upload</button>
        </>
      )}
      {error && (
        <p className="oops" role="alert">
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M12 7.500v5M12 16v.010" /></svg>
          {error}
          <button aria-label="Dismiss" onClick={() => setError("")}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7l10 10M17 7L7 17" /></svg>
          </button>
        </p>
      )}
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
