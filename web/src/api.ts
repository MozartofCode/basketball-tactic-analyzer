export type Path = {
  offense: boolean;
  role: string | null;
  points: [number, number][];
  mark?: number;
  /** How many points after the start of the play the path begins. */
  from?: number;
};

export type Card = {
  id: string;
  play: string;
  team: 0 | 1;
  team_name: string;
  game_name: string;
  start: number;
  diagram: Path[];
};

export type Play = {
  id: number;
  /** The video it is from. */
  game: string;
  play: string;
  team: 0 | 1;
  start: number;
  end: number;
  confidence: number;
  diagram: Path[];
  /** How the play was defended, read from the drawing; null when unclear. */
  scheme?: "man" | "zone" | null;
  /** The coach's tag if there is one, otherwise the app's read; null or empty when unclear. */
  coverage: string | null;
  /** What a coach adds in the report; empty until they do. */
  note: string;
};

/** A play from any finished video, with its teams named and how it was defended. */
export type Found = Pick<Play, "id" | "game" | "play" | "team" | "start" | "end" | "confidence" | "diagram"> & {
  game_name: string;
  offense: string;
  defense: string;
  scheme: "man" | "zone" | null;
  coverage: "switch" | "stay" | null;
  side: "left" | "middle" | "right" | null;
};

export type Reply = {
  question: string;
  understood: string[];
  answer: string;
  table: { label: string; count: number }[] | null;
  plays: Found[];
  examples: string[];
};

export type Tags = Partial<{ note: string }>;

/** Plays are numbered 1, 2, 3, so every address of one goes through its video's long random id. */
type Ref = Pick<Play, "id" | "game">;
const at = (play: Ref) => `/games/${play.game}/plays/${play.id}`;
export const clipUrl = (play: Ref) => `/api${at(play)}/clip`;

export type Label = {
  id: number;
  play: string;
  team: 0 | 1;
  start: number;
  end: number;
  unsure: number;
};

/** A play someone suggested for a test video, to confirm with a yes or a no. */
export type Candidate = Pick<Label, "play" | "team" | "start" | "end">;

export type Verdict = {
  play: string;
  team: 0 | 1;
  start: number;
  end: number;
  verdict: "found" | "missed" | "false" | "unsure";
  team_right?: boolean;
};

export type Result = {
  videos: number;
  plays: number;
  recall: number | null;
  recall_range: [number, number] | null;
  precision: number | null;
  precision_range: [number, number] | null;
  average_f1: number | null;
  team_right: number | null;
  table: { play: string; found: number; false: number; missed: number; f1: number | null }[];
};

export type Game = {
  id: string;
  name: string;
  seconds: number;
  status: "queued" | "running" | "done" | "failed";
  stage: string;
  progress: number;
  error: string | null;
  team_a: string;
  team_b: string;
  example?: number;
  away?: string;
  home?: string;
  team0?: string; // the NBA team the app tracks as team 0, when known
  play_count?: number;
  plays?: Play[];
  labels?: Label[];
  review?: Verdict[];
  test: number;
  labeled: number;
  train: number;
  label_count?: number;
};

/**
 * The public website, built with VITE_ONLINE=1. Everyone sees the same example videos there, so they
 * can't be changed, and a visitor's own video is analyzed in rounds while its page is open.
 */
export const ONLINE = import.meta.env.VITE_ONLINE === "1";
export const MAX_SECONDS = ONLINE ? 60 : 15 * 60;
export const MAX_BYTES = ONLINE ? 150_000_000 : 3 * 1024 ** 3;

const OFFLINE = ONLINE
  ? "The website isn't responding. Check your connection and try again."
  : "The app's server isn't responding. Check that it is still running in the terminal.";

/** A refusal from the server, with its status so a page can tell "gone" from "try again". */
export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function call<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new Error(OFFLINE);
  }
  if (!response.ok) throw new ApiError(problem(await response.text(), response.status), response.status);
  return response.status === 204 ? (undefined as T) : response.json();
}

function problem(body: string, status: number): string {
  try {
    const { detail } = JSON.parse(body);
    if (typeof detail === "string") return detail;
  } catch {
    // not JSON, so use the general message
  }
  return status >= 500 ? OFFLINE : "That didn't work. Check what you entered and try again.";
}

export const askGame = (question: string) => call<Reply>(`/ask?q=${encodeURIComponent(question)}`);
export const getDefense = () => call<Found[]>("/defense");
export const getExamples = () => call<Game[]>("/examples");
export const getGame = (id: string) => call<Game>(`/games/${id}`);
export const getAccuracy = () => call<{ games: Game[]; result: Result | null }>("/accuracy");
export const getCandidates = (id: string) => call<Candidate[]>(`/games/${id}/candidates`);
export const getTraining = () => call<{ games: Game[]; needed: number }>("/training");
export const finishLabels = (id: string) => call<Game>(`/games/${id}/labeled`, { method: "POST" });
export const deleteLabel = (id: number) => call<void>(`/labels/${id}`, { method: "DELETE" });
export const addLabel = (game: string, label: Omit<Label, "id" | "unsure"> & { unsure: boolean }) =>
  call<Label[]>(`/games/${game}/labels`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(label),
  });
export const tagPlay = (play: Ref, tags: Tags) =>
  call<Play>(at(play), {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(tags),
  });
export const sharePlay = (play: Ref) => call<{ id: string }>(`${at(play)}/share`, { method: "POST" });
export const getCard = (id: string) => call<Card>(`/cards/${id}`);
export const deleteGame = (id: string) => call<void>(`/games/${id}`, { method: "DELETE" });
export const changeGame = (id: string, changes: Partial<Game>) =>
  call<Game>(`/games/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(changes),
  });

const wait = (seconds: number) => new Promise((done) => setTimeout(done, seconds * 1000));

/** The public website only accepts small requests, so a video goes there in parts. */
function uploadInParts(file: File, onProgress: (share: number) => void) {
  const stop = new AbortController();
  const signal = stop.signal;
  async function send(): Promise<Game> {
    const { id, part_bytes } = await call<{ id: string; part_bytes: number }>("/uploads", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: file.name, size: file.size }),
      signal,
    });
    for (let n = 0; n * part_bytes < file.size; n++) {
      const body = file.slice(n * part_bytes, (n + 1) * part_bytes);
      for (let attempt = 1; ; attempt++) {
        try {
          await call<void>(`/uploads/${id}/${n}`, {
            method: "PUT", headers: { "Content-Type": "application/octet-stream" }, body, signal,
          });
          break;
        } catch (e) {
          if (signal.aborted || attempt === 3 || (e instanceof ApiError && e.status < 500)) throw e;
          await wait(attempt);
        }
      }
      onProgress(Math.min(1, ((n + 1) * part_bytes) / file.size));
    }
    return getGame(id);
  }
  const done = send().catch((e: Error) => {
    throw signal.aborted ? new DOMException("Cancelled", "AbortError") : e;
  });
  return { done, cancel: () => stop.abort() };
}

/**
 * Keep the public website working on a video until it is finished, one round after another. The
 * rounds are saved there, so closing the page loses at most the round that is running.
 */
export async function analyzeOnline(id: string, onProgress: (share: number) => void, signal: AbortSignal) {
  for (let trouble = 0; !signal.aborted; ) {
    let last = "stopped";
    try {
      const response = await fetch(`/api/uploads/${id}/work`, { method: "POST", signal });
      if (response.ok && response.body) {
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        for (let text = ""; ; ) {
          const { value, done } = await reader.read();
          const lines = (text + (value ?? "")).split("\n");
          text = lines.pop()!;
          for (const line of lines) {
            const report: { status: string; progress?: number | null } = JSON.parse(line);
            last = report.status;
            if (report.progress != null) onProgress(report.progress);
          }
          if (done) break;
        }
      }
    } catch {
      if (signal.aborted) return;
    }
    if (last === "done" || last === "failed" || last === "gone") return;
    if (last === "more") trouble = 0;
    else if (last === "waiting") await wait(10);
    else if (++trouble === 4) throw new Error("The analysis keeps stopping. Reload this page to try again.");
    else await wait(5 * trouble);
  }
}

/** fetch cannot report upload progress, so this uses XMLHttpRequest. */
export function uploadVideo(file: File, test: boolean, onProgress: (share: number) => void) {
  if (ONLINE) return uploadInParts(file, onProgress);
  const request = new XMLHttpRequest();
  const done = new Promise<Game>((resolve, reject) => {
    request.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    request.onload = () =>
      request.status === 201
        ? resolve(JSON.parse(request.responseText))
        : reject(new Error(problem(request.responseText, request.status)));
    request.onerror = () => reject(new Error(OFFLINE));
    request.onabort = () => reject(new DOMException("Cancelled", "AbortError"));
    request.open("POST", `/api/games?name=${encodeURIComponent(file.name)}&test=${test}`);
    request.setRequestHeader("Content-Type", "application/octet-stream");
    request.send(file);
  });
  return { done, cancel: () => request.abort() };
}

/**
 * The videos added from this browser, newest first. Only their ids are kept, and only here: the
 * server has no list of uploads, so this is how a video is found again after its page is closed.
 */
export function myVideos(): string[] {
  try {
    const ids: unknown = JSON.parse(localStorage.getItem("videos") ?? "[]");
    return Array.isArray(ids) ? ids.filter((id) => typeof id === "string") : [];
  } catch {
    return []; // storage is off, or holds something else
  }
}

function keep(ids: string[]) {
  try {
    localStorage.setItem("videos", JSON.stringify(ids.slice(0, 50)));
  } catch {
    // storage is off: the list is just not remembered
  }
}

export const rememberVideo = (id: string) => keep([id, ...myVideos().filter((v) => v !== id)]);
export const forgetVideo = (id: string) => keep(myVideos().filter((v) => v !== id));

export const clock = (seconds: number) => {
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
};

export const PLAY_NOTES: Record<string, string> = {
  pick_and_roll: "A screen for the ball handler, then the screener dives or pops.",
  handoff: "The ball changes hands as two teammates cross.",
  isolation: "One player takes a defender on while the rest clear out.",
  post_up: "A player backs a defender down near the basket.",
  off_ball_screen: "A screen away from the ball to free a cutter or shooter.",
};

export const PLAY_NAMES: Record<string, string> = {
  pick_and_roll: "Pick and Roll",
  handoff: "Handoff",
  isolation: "Isolation",
  post_up: "Post-Up",
  off_ball_screen: "Off-Ball Screen",
};
