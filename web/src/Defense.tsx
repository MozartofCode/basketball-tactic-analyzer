import { useEffect, useMemo, useState } from "react";
import { getDefense, type Found } from "./api";
import { Badge } from "./Badge";
import { Clips, readName } from "./Clips";
import { TEAMS } from "./nba";

type Pick = { kind: "scheme" | "coverage"; read: string };
const FIRST: Pick = { kind: "scheme", read: "man" }; // shown when the page opens
const ALL: Pick[] = [FIRST, { kind: "scheme", read: "zone" }, { kind: "coverage", read: "drop" }, { kind: "coverage", read: "switch" }];
export const READ_COLORS: Record<string, string> = {
  man: "#17233c", zone: "#c2500c", drop: "#157a4a", switch: "#1a6fb0",
};
const NOTES: Record<string, string> = {
  man: "Defenders travel with the players they guard.",
  zone: "Defenders stay in their areas while attackers cross the floor.",
  drop: "The screener's defender waits below the screen, between the ball and the rim.",
  switch: "The two defenders trade players at the screen.",
};

function Reads({ kind, from, reads, pick, setPick }: {
  kind: Pick["kind"]; from: Found[]; reads: string[]; pick: Pick | null; setPick: (pick: Pick) => void;
}) {
  return (
    <ul className="reads">
      {reads.map((read) => {
        const count = from.filter((p) => p[kind] === read).length;
        const on = pick?.kind === kind && pick.read === read;
        return (
          <li key={read}>
            <button aria-pressed={on} disabled={count === 0} onClick={() => setPick({ kind, read })}>
              <span>{readName(read)}</span>
              <i><b style={{ width: `${(count / Math.max(from.length, 1)) * 100}%`, background: READ_COLORS[read] }} /></i>
              <strong>{count}</strong>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** How every play was defended: man or zone, and the coverage of each pick and roll. */
export function Defense({ team: address }: { team: string }) {
  const [plays, setPlays] = useState<Found[] | null>(null);
  const [error, setError] = useState("");
  const [wanted, setPick] = useState<Pick>(FIRST);
  useEffect(() => setPick(FIRST), [address]); // another team starts on man to man again
  let team = "";
  try {
    team = decodeURIComponent(address);
  } catch {
    // a broken address shows every defense
  }

  useEffect(() => {
    getDefense().then(setPlays, (e: Error) => setError(e.message));
    document.title = "Coverages | Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, []);

  const teams = useMemo(
    () => [...new Set((plays ?? []).map((p) => p.defense))].filter((name) => !/^Team \d$/.test(name)).sort(),
    [plays],
  );
  const mine = useMemo(() => (plays ?? []).filter((p) => !team || p.defense === team), [plays, team]);
  const screens = useMemo(() => mine.filter((p) => p.play === "pick_and_roll"), [mine]);
  const matching = (one: Pick) => (one.kind === "scheme" ? mine : screens).filter((p) => p[one.kind] === one.read);
  // The bar that was chosen, or the first one with plays when this defense has none of those.
  const pick = [wanted, ...ALL].find((one) => matching(one).length > 0) ?? null;
  const chosen = useMemo(() => (pick ? matching(pick) : []), [pick?.kind, pick?.read, mine, screens]);

  return (
    <main className="coach">
      <header>
        <h1>Coverages</h1>
        {teams.length > 0 && (
          <nav className="strip wrap" aria-label="Defending team">
            <ul>
              <li><a className="all" href="#/coverages" aria-current={team ? undefined : "true"}>All teams</a></li>
              {teams.map((name) => {
                const known = TEAMS.find((t) => t.name === name);
                return (
                  <li key={name}>
                    <a
                      className={known ? undefined : "all"}
                      href={`#/coverages/${encodeURIComponent(name)}`}
                      style={known && ({ "--team": known.color } as React.CSSProperties)}
                      aria-current={team === name ? "true" : undefined}
                      aria-label={`${name} defense`}
                      title={name}
                    >
                      {known ? <Badge team={known} /> : name}
                    </a>
                  </li>
                );
              })}
            </ul>
          </nav>
        )}
        {error && <p className="error" role="alert">{error}</p>}
      </header>
      {plays && plays.length === 0 && (
        <p>No plays yet. <a href="#/analyze">Analyze a video</a> and its defense shows up here.</p>
      )}
      {plays && plays.length > 0 && (
        <>
          <div className="panels">
            <section className="panel">
              <h2>Man or Zone</h2>
              <Reads kind="scheme" from={mine} reads={["man", "zone"]} pick={pick} setPick={setPick} />
            </section>
            <section className="panel">
              <h2>Pick and Roll Coverage</h2>
              <Reads kind="coverage" from={screens} reads={["drop", "switch"]} pick={pick} setPick={setPick} />
            </section>
          </div>
          {pick && (
            <section className="panel" aria-live="polite">
              <h2>{readName(pick.read)} <small>{chosen.length === 1 ? "1 play" : `${chosen.length} plays`}</small></h2>
              <p className="note">{NOTES[pick.read]}</p>
              <Clips plays={chosen} />
            </section>
          )}
        </>
      )}
    </main>
  );
}
