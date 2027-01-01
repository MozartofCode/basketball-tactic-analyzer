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
  play: string;
  team: 0 | 1;
  start: number;
  end: number;
  confidence: number;
  diagram: Path[];
  /** What a coach adds in the report; empty until they do. */
  outcome: string;
  coverage: string;
  note: string;
  starred: number;
};

export type Tags = Partial<{ outcome: string; coverage: string; note: string; starred: boolean }>;

export type Label = {
  id: number;
  play: string;
  team: 0 | 1;
  start: number;
  end: number;
  unsure: number;
};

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

const OFFLINE = "The app's server isn't responding. Check that it is still running in the terminal.";

async function call<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw new Error(OFFLINE);
  }
  if (!response.ok) throw new Error(problem(await response.text(), response.status));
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

export const listGames = () => call<Game[]>("/games");
export const getExamples = () => call<Game[]>("/examples");
export const getGame = (id: string) => call<Game>(`/games/${id}`);
export const getAccuracy = () => call<{ games: Game[]; result: Result | null }>("/accuracy");
export const getTraining = () => call<{ games: Game[]; needed: number }>("/training");
export const finishLabels = (id: string) => call<Game>(`/games/${id}/labeled`, { method: "POST" });
export const deleteLabel = (id: number) => call<void>(`/labels/${id}`, { method: "DELETE" });
export const addLabel = (game: string, label: Omit<Label, "id" | "unsure"> & { unsure: boolean }) =>
  call<Label[]>(`/games/${game}/labels`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(label),
  });
export const tagPlay = (id: number, tags: Tags) =>
  call<Play>(`/plays/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(tags),
  });
export const sharePlay = (id: number) => call<{ id: string }>(`/plays/${id}/share`, { method: "POST" });
export const getCard = (id: string) => call<Card>(`/cards/${id}`);
export type Page = Pick<Card, "play" | "team" | "team_name" | "start" | "diagram"> & { id: number; note: string };
export type Reply = {
  id: number;
  page: number | null;
  name: string;
  kind: "open" | "got_it" | "question";
  text: string;
};
/** A coach's starred plays on one link. The replies come only with the coach's key. */
export type Playbook = { id: string; title: string; pages: Page[]; replies?: Reply[] };
export type Shared = { id: string; key: string };

export const getShared = (game: string) => call<Shared | null>(`/games/${game}/playbook`);
export const publishPlaybook = (game: string) => call<Shared>(`/games/${game}/playbook`, { method: "POST" });
export const getPlaybook = (id: string, key = "") =>
  call<Playbook>(`/playbooks/${id}${key ? `?key=${encodeURIComponent(key)}` : ""}`);
export const sendReply = (id: string, reply: Omit<Reply, "id" | "text"> & { text?: string }) =>
  call<null>(`/playbooks/${id}/replies`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(reply),
  });
export const deleteGame = (id: string) => call<void>(`/games/${id}`, { method: "DELETE" });
export const changeGame = (id: string, changes: Partial<Game>) =>
  call<Game>(`/games/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(changes),
  });

/** fetch cannot report upload progress, so this uses XMLHttpRequest. */
export function uploadVideo(file: File, test: boolean, onProgress: (share: number) => void) {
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
