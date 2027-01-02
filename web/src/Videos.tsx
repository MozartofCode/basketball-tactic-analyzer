import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError, changeGame, clock, deleteGame, forgetVideo, getGame, MAX_BYTES, MAX_SECONDS, myVideos, ONLINE,
  rememberVideo, uploadVideo,
  type Game,
} from "./api";
import { Jersey } from "./Jersey";

export function Analyze() {
  useEffect(() => {
    document.title = "Analyze a Video | Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, []);
  return (
    <main className="home analyze">
      <h1>Analyze a Video</h1>
      {ONLINE && (
        <p>
          Up to 60 seconds of game film from the main sideline camera. This website runs on a small
          free computer, so a 40-second video takes about 15 minutes.
        </p>
      )}
      <Upload
        onDone={(game) => {
          rememberVideo(game.id);
          location.hash = `#/${game.id}`;
        }}
      />
      <Mine />
    </main>
  );
}

/** The videos added from this browser: open one again, name its teams, or delete it. */
function Mine() {
  const [games, setGames] = useState<Game[] | null>(null);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    const found = await Promise.all(
      myVideos().map((id) =>
        getGame(id).catch((e: Error) => {
          if (e instanceof ApiError && e.status === 404) forgetVideo(id); // deleted, or a day old
          else setError(e.message);
          return null;
        }),
      ),
    );
    setGames(found.filter((g) => g !== null));
  }, []);
  const busy = games?.some((g) => g.status === "queued" || g.status === "running");
  useEffect(() => void refresh(), [refresh]);
  useEffect(() => {
    if (!busy || ONLINE) return; // online a video only moves on while its own page is open
    const timer = setInterval(refresh, 2000);
    return () => clearInterval(timer);
  }, [busy, refresh]);

  async function remove(game: Game) {
    if (!confirm(`Delete "${game.name}" and its clips? This can't be undone.`)) return;
    try {
      await deleteGame(game.id);
      forgetVideo(game.id);
    } catch (e) {
      setError((e as Error).message);
    }
    refresh();
  }

  if (!games?.length) return error ? <p className="error" role="alert">{error}</p> : null;
  return (
    <section className="mine">
      <h2>Your Videos</h2>
      <p className="note">
        Kept for 24 hours.{" "}
        {ONLINE
          ? "Open a video that isn't finished to carry on with it."
          : "Name the two teams so Ask the Game and Coverages can count their plays."}{" "}
        This list lives in this browser only: to open a video somewhere else, or in a private
        window, copy its link.
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      <ul className="games">
        {games.map((game) => (
          <li key={game.id}>
            <a href={`#/${game.id}`}>
              <strong>{game.name}</strong>
              <span>{state(game)}</span>
            </a>
            {game.status === "done" && !!game.plays?.length && (
              <span className="naming">
                <TeamName game={game} side={0} onError={setError} />
                <TeamName game={game} side={1} onError={setError} />
              </span>
            )}
            <button className="quiet" onClick={() => remove(game)} aria-label={`Delete ${game.name}`}>
              Delete
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

const state = (game: Game) =>
  game.status === "queued" ? (ONLINE ? "Not finished yet" : "Waiting to be analyzed")
  : game.status === "running" ? `Analyzing, ${Math.round(game.progress * 100)}%`
  : game.status === "failed" ? "Couldn't be analyzed"
  : `${game.plays?.length === 1 ? "1 play" : `${game.plays?.length ?? 0} plays`}, ${clock(game.seconds)}`;

/** One team's name, saved when the box is left. The shirt shows which team it is in the clips. */
function TeamName({ game, side, onError }: { game: Game; side: 0 | 1; onError: (message: string) => void }) {
  const field = side === 0 ? "team_a" : "team_b";
  const [saved, setSaved] = useState(game[field]);
  function save(box: HTMLInputElement) {
    const name = box.value.trim();
    if (!name) box.value = saved; // a team needs a name
    else if (name !== saved) {
      changeGame(game.id, { [field]: name }).then(
        (g) => setSaved(g[field]),
        (e: Error) => onError(e.message),
      );
    }
  }
  return (
    <label>
      <Jersey game={game.id} side={side} />
      <input
        defaultValue={saved}
        maxLength={40}
        aria-label={`Name of team ${side + 1} in ${game.name}`}
        onBlur={(e) => save(e.target)}
        onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
      />
    </label>
  );
}

const LONGEST = ONLINE ? "60 seconds" : "15 minutes";
const BIGGEST = ONLINE ? "150 MB" : "3 GB";
const TYPES = /\.(mp4|mov|m4v|mkv|webm)$/i;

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
  const busy = useRef(false); // set at once, so a second drop can't start a second upload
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
    if (!file || busy.current) return;
    setError("");
    // Checked here as well as on the server, which can only refuse a big file by hanging up.
    if (!TYPES.test(file.name)) return setError("Choose an MP4, MOV, M4V, MKV or WebM video.");
    if (file.size > MAX_BYTES) return setError(`This file is over ${BIGGEST}. Trim it and try again.`);
    busy.current = true;
    try {
      if ((await length(file)) > MAX_SECONDS + (ONLINE ? 1 : 0)) {
        setError(`This video is longer than ${LONGEST}. Trim it and try again.`);
        return;
      }
      setShare(0);
      const upload = uploadVideo(file, test, setShare);
      cancel.current = upload.cancel;
      const game = await upload.done;
      cancel.current = undefined;
      onDone(game);
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError((e as Error).message);
    } finally {
      busy.current = false;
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
