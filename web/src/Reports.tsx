import { useEffect, useMemo, useState } from "react";
import { PLAY_NAMES } from "./api";
import { Badge } from "./Badge";
import { examplesFor, TEAMS, useExamples, type Team } from "./nba";

const PLAYS = Object.keys(PLAY_NAMES);
type Row = { team: Team; videos: number; total: number; counts: Record<string, number> };

/** What every team ran, side by side. Each number opens that team's clips of that play. */
export function Reports() {
  const { examples, error } = useExamples();
  const [by, setBy] = useState("total");
  const [share, setShare] = useState(false);
  useEffect(() => {
    document.title = "Reports | Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, []);

  const rows = useMemo<Row[]>(() => {
    if (!examples) return [];
    return TEAMS.map((team) => {
      // The same videos as the team's own page, so the numbers here match the clips there.
      const games = examplesFor(team.code, examples).filter((g) => g.status === "done");
      const counts: Record<string, number> = {};
      for (const p of games.flatMap((g) => g.plays!)) counts[p.play] = (counts[p.play] ?? 0) + 1;
      const total = Object.values(counts).reduce((a, b) => a + b, 0);
      return { team, videos: games.length, total, counts };
    });
  }, [examples]);

  const value = (row: Row, column: string) =>
    column === "total" ? row.total
    : share ? (row.total ? (row.counts[column] ?? 0) / row.total : 0)
    : (row.counts[column] ?? 0);
  const sorted = [...rows].sort(
    (a, b) => value(b, by) - value(a, by) || b.total - a.total || a.team.name.localeCompare(b.team.name),
  );
  const most = Math.max(1, ...rows.flatMap((r) => PLAYS.map((p) => value(r, p))));
  const videos = rows.length && examples ? examples.filter((g) => g.status === "done").length : 0;
  const plays = rows.reduce((sum, r) => sum + r.total, 0);

  const head = (column: string, label: string) => (
    <th key={column} aria-sort={by === column ? "descending" : undefined}>
      <button className="sort" onClick={() => setBy(column)}>{label}</button>
    </th>
  );

  return (
    <main className="wide reports">
      <h1>Reports</h1>
      <p className="lead">
        What each team ran in the footage analyzed so far. Pick a number to watch those clips.
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {examples && plays === 0 && (
        <p className="note">
          No team footage has been analyzed yet. Run <code>uv run python scripts/add_example_videos.py</code> to
          add some.
        </p>
      )}
      {plays > 0 && (
        <>
          <div className="segments" role="group" aria-label="Show">
            <button aria-pressed={!share} onClick={() => setShare(false)}>Counts</button>
            <button aria-pressed={share} onClick={() => setShare(true)}>Share of plays</button>
          </div>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Team</th>
                  <th>Videos</th>
                  {head("total", "Plays")}
                  {PLAYS.map((p) => head(p, PLAY_NAMES[p]))}
                </tr>
              </thead>
              <tbody>
                {sorted.map((row) => (
                  <tr key={row.team.code}>
                    <th>
                      <a href={`#/teams/${row.team.code}`}>
                        <Badge team={row.team} />
                        {row.team.city} {row.team.name}
                      </a>
                    </th>
                    <td>{row.videos}</td>
                    <td><b>{row.total}</b></td>
                    {PLAYS.map((p) => {
                      const count = row.counts[p] ?? 0;
                      if (!count) return <td key={p} className="none">0</td>;
                      return (
                        <td key={p}>
                          <a
                            href={`#/teams/${row.team.code}/${p}`}
                            aria-label={`${row.team.name}, ${PLAY_NAMES[p]}: ${count}. Watch the clips`}
                          >
                            {share ? `${Math.round((count / row.total) * 100)}%` : count}
                            <i style={{ width: `${(value(row, p) / most) * 100}%`, background: row.team.color }} />
                          </a>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="note">
            From {videos} short videos and {plays} plays. The app finds about a third of the plays
            that happen, so read these as a sample of what a team runs, not a full count.{" "}
            <a href="#/accuracy">How often it is right</a>
          </p>
        </>
      )}
    </main>
  );
}
