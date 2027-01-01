import { useCallback, useEffect, useState } from "react";
import { getExamples, type Game } from "./api";

export type Team = {
  code: string;
  city: string;
  name: string;
  conference: "East" | "West";
  division: string;
  color: string; // dark enough for white text
  accent: string;
};

const team = (
  code: string, city: string, name: string, conference: Team["conference"], division: string,
  color: string, accent: string,
): Team => ({ code, city, name, conference, division, color, accent });

/** In division order, so the picker reads like the standings page. */
export const TEAMS: Team[] = [
  team("bos", "Boston", "Celtics", "East", "Atlantic", "#007a33", "#ba9653"),
  team("bkn", "Brooklyn", "Nets", "East", "Atlantic", "#1c1c1c", "#9ea2a2"),
  team("nyk", "New York", "Knicks", "East", "Atlantic", "#1d5fa8", "#f58426"),
  team("phi", "Philadelphia", "76ers", "East", "Atlantic", "#1a4fa0", "#ed174c"),
  team("tor", "Toronto", "Raptors", "East", "Atlantic", "#b4112f", "#1c1c1c"),
  team("chi", "Chicago", "Bulls", "East", "Central", "#c20e3a", "#1c1c1c"),
  team("cle", "Cleveland", "Cavaliers", "East", "Central", "#860038", "#fdbb30"),
  team("det", "Detroit", "Pistons", "East", "Central", "#1d42ba", "#c8102e"),
  team("ind", "Indiana", "Pacers", "East", "Central", "#002d62", "#fdbb30"),
  team("mil", "Milwaukee", "Bucks", "East", "Central", "#00471b", "#eee1c6"),
  team("atl", "Atlanta", "Hawks", "East", "Southeast", "#c8102e", "#fdb927"),
  team("cha", "Charlotte", "Hornets", "East", "Southeast", "#1d1160", "#00a3b4"),
  team("mia", "Miami", "Heat", "East", "Southeast", "#98002e", "#f9a01b"),
  team("orl", "Orlando", "Magic", "East", "Southeast", "#0a63ad", "#c4ced4"),
  team("was", "Washington", "Wizards", "East", "Southeast", "#002b5c", "#e31837"),
  team("den", "Denver", "Nuggets", "West", "Northwest", "#0e2240", "#fec524"),
  team("min", "Minnesota", "Timberwolves", "West", "Northwest", "#0c2340", "#78be20"),
  team("okc", "Oklahoma City", "Thunder", "West", "Northwest", "#0a68a8", "#ef3b24"),
  team("por", "Portland", "Trail Blazers", "West", "Northwest", "#c22b30", "#1c1c1c"),
  team("uta", "Utah", "Jazz", "West", "Northwest", "#3b1f6b", "#f9a01b"),
  team("gsw", "Golden State", "Warriors", "West", "Pacific", "#1d428a", "#ffc72c"),
  team("lac", "LA", "Clippers", "West", "Pacific", "#12173f", "#c8102e"),
  team("lal", "Los Angeles", "Lakers", "West", "Pacific", "#552583", "#fdb927"),
  team("phx", "Phoenix", "Suns", "West", "Pacific", "#3a1d7a", "#e56020"),
  team("sac", "Sacramento", "Kings", "West", "Pacific", "#5a2d81", "#9ea2a2"),
  team("dal", "Dallas", "Mavericks", "West", "Southwest", "#00538c", "#b8c4ca"),
  team("hou", "Houston", "Rockets", "West", "Southwest", "#ba0c2f", "#c4ced4"),
  team("mem", "Memphis", "Grizzlies", "West", "Southwest", "#2f4a7a", "#f5b112"),
  team("nop", "New Orleans", "Pelicans", "West", "Southwest", "#0c2340", "#c8102e"),
  team("sas", "San Antonio", "Spurs", "West", "Southwest", "#2b2f33", "#c4ced4"),
];

export const BY_CODE = new Map(TEAMS.map((t) => [t.code, t]));
export const PER_TEAM = 5;

/**
 * A team's examples, each holding only the plays that team ran: finished ones with the most plays
 * first, so the page has something to show. A finished game is left out until it is known which
 * of its two teams is which.
 */
export function examplesFor(code: string, examples: Game[]): Game[] {
  return examples
    .filter((g) => (g.away === code || g.home === code) && (g.team0 || g.status !== "done"))
    .map((g) => ({ ...g, plays: g.plays!.filter((p) => p.team === (g.team0 === code ? 0 : 1)) }))
    .sort(
      (a, b) =>
        Number(b.status === "done") - Number(a.status === "done") ||
        b.plays.length - a.plays.length ||
        a.name.localeCompare(b.name),
    )
    .slice(0, PER_TEAM);
}

/** Every example video, refreshed while some are still being analyzed. */
export function useExamples() {
  const [examples, setExamples] = useState<Game[] | null>(null);
  const [error, setError] = useState("");
  const refresh = useCallback(
    () =>
      getExamples().then(
        (found) => {
          setExamples(found);
          setError("");
        },
        (e: Error) => setError(e.message),
      ),
    [],
  );
  const busy = examples?.some((g) => g.status === "queued" || g.status === "running");
  useEffect(() => void refresh(), [refresh]);
  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(refresh, 4000);
    return () => clearInterval(timer);
  }, [busy, refresh]);
  return { examples, error };
}
