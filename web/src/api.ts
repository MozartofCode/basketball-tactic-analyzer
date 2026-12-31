export type Path = {
  offense: boolean;
  role: string | null;
  points: [number, number][];
  mark?: number;
};

export type Play = {
  id: number;
  play: string;
  team: 0 | 1;
  start: number;
  end: number;
  confidence: number;
  diagram: Path[];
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
  play_count?: number;
  plays?: Play[];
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
export const getGame = (id: string) => call<Game>(`/games/${id}`);
export const deleteGame = (id: string) => call<void>(`/games/${id}`, { method: "DELETE" });
export const changeGame = (id: string, changes: Partial<Game>) =>
  call<Game>(`/games/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(changes),
  });

/** fetch cannot report upload progress, so this uses XMLHttpRequest. */
export function uploadVideo(file: File, onProgress: (share: number) => void) {
  const request = new XMLHttpRequest();
  const done = new Promise<Game>((resolve, reject) => {
    request.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    request.onload = () =>
      request.status === 201
        ? resolve(JSON.parse(request.responseText))
        : reject(new Error(problem(request.responseText, request.status)));
    request.onerror = () => reject(new Error(OFFLINE));
    request.onabort = () => reject(new DOMException("Cancelled", "AbortError"));
    request.open("POST", `/api/games?name=${encodeURIComponent(file.name)}`);
    request.setRequestHeader("Content-Type", "application/octet-stream");
    request.send(file);
  });
  return { done, cancel: () => request.abort() };
}

export const clock = (seconds: number) => {
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
};

export const PLAY_NAMES: Record<string, string> = {
  pick_and_roll: "Pick and roll",
  handoff: "Handoff",
  isolation: "Isolation",
  post_up: "Post-up",
  off_ball_screen: "Off-ball screen",
};
