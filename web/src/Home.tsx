import { useCallback, useEffect, useRef, useState } from "react";
import { clock, deleteGame, listGames, uploadVideo, type Game } from "./api";

export function Home() {
  const [games, setGames] = useState<Game[] | null>(null);
  const [error, setError] = useState("");
  const refresh = useCallback(
    () => listGames().then(setGames, (e: Error) => setError(e.message)),
    [],
  );
  const busy = games?.some((g) => g.status === "queued" || g.status === "running");
  useEffect(() => void refresh(), [refresh]);
  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(refresh, 1500);
    return () => clearInterval(timer);
  }, [busy, refresh]);

  async function remove(game: Game) {
    if (!confirm(`Delete "${game.name}" and its clips from this app? This can't be undone.`)) return;
    try {
      await deleteGame(game.id);
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
    refresh();
  }

  return (
    <main className="home">
      <h1>See the plays each team ran</h1>
      <p className="lead">
        Add broadcast footage from the main sideline camera. You get every pick and roll, handoff,
        isolation, post-up and off-ball screen the app recognizes, each with its own clip.
      </p>
      <Upload onDone={(game) => (location.hash = `#/${game.id}`)} />
      {error && <p className="error" role="alert">{error}</p>}
      {games && games.length > 0 && (
        <section>
          <h2>Your videos</h2>
          <ul className="games">
            {games.map((game) => (
              <li key={game.id}>
                <a href={`#/${game.id}`}>
                  <strong>{game.name}</strong>
                  <span>{summary(game)}</span>
                </a>
                <button className="quiet" onClick={() => remove(game)} aria-label={`Delete ${game.name}`}>
                  Delete
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}

function summary(game: Game): string {
  if (game.status === "queued") return "Waiting to start";
  if (game.status === "running") return `Analyzing, ${Math.round(game.progress * 100)}%`;
  if (game.status === "failed") return "Couldn't be analyzed";
  const plays = game.play_count === 1 ? "1 play" : `${game.play_count} plays`;
  return `${plays} in ${clock(game.seconds)}`;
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
          <p>or drop it here. MP4, MOV, MKV or WebM, up to 15 minutes.</p>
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
