import { useCallback, useEffect, useState } from "react";
import { clock, deleteGame, getAccuracy, ONLINE, PLAY_NAMES, type Game, type Result } from "./api";
import { Upload } from "./Videos";

const percent = (share: number | null) => (share === null ? "n/a" : `${Math.round(share * 100)}%`);

export function Accuracy() {
  const [data, setData] = useState<{ games: Game[]; result: Result | null } | null>(null);
  const [error, setError] = useState("");
  const refresh = useCallback(
    () =>
      getAccuracy().then(
        (d) => {
          setData(d);
          setError("");
        },
        (e: Error) => setError(e.message),
      ),
    [],
  );
  const busy = data?.games.some((g) => g.status === "queued" || g.status === "running");
  useEffect(() => void refresh(), [refresh]);
  useEffect(() => {
    document.title = "Accuracy | Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, []);
  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(refresh, 2000);
    return () => clearInterval(timer);
  }, [busy, refresh]);

  async function remove(game: Game) {
    if (!confirm(`Delete "${game.name}" and its labels? This can't be undone.`)) return;
    await deleteGame(game.id).catch((e: Error) => setError(e.message));
    refresh();
  }

  if (data?.result && ONLINE) {
    return <main className="home"><h1>How Often Is It Right?</h1><Report result={data.result} /></main>;
  }
  if (!data) return <main className="home">{error && <p className="error" role="alert">{error}</p>}</main>;
  const { result } = data;
  // Names sort steadily, so the list does not move around as videos are finished.
  const games = [...data.games].sort((a, b) => a.name.localeCompare(b.name));
  const next = games.find((g) => g.status === "done" && !g.labeled);
  const failed = games.filter((g) => g.status === "failed").length;
  return (
    <main className="home">
      <h1>How Often Is It Right?</h1>
      {result ? (
        <Report result={result} />
      ) : (
        <p className="lead">
          For each video, answer yes or no to the plays suggested for it, add any that are
          missing, then compare with what the app found. The suggestions are the app's and AI
          reviewers' mixed together, and you aren't told which is which.
        </p>
      )}
      {next && (
        <a className="primary" href={`#/label/${next.id}`}>
          {result ? "Label the next video" : "Start labeling"}
        </a>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <section>
        <h2>Test Videos</h2>
        {games.length === 0 && <p>Add a video below to start the test.</p>}
        <ul className="games">
          {games.map((game) => (
            <li key={game.id}>
              {game.status === "done" ? (
                <a href={`#/label/${game.id}`}><Row game={game} /></a>
              ) : (
                <div className="row"><Row game={game} /></div>
              )}
              <button className="quiet" onClick={() => remove(game)} aria-label={`Delete ${game.name}`}>
                Delete
              </button>
            </li>
          ))}
        </ul>
        {failed > 0 && (
          <p className="note">
            Videos that couldn't be analyzed are left out of the result, which makes it look a
            little better than it is.
          </p>
        )}
      </section>
      <details>
        <summary>Add a test video</summary>
        <p>Use footage you haven't already looked at in this app, so the result stays fair.</p>
        <Upload test onDone={refresh} />
      </details>
    </main>
  );
}

function Row({ game }: { game: Game }) {
  const state =
    game.status === "queued" ? "Waiting to be analyzed"
    : game.status === "running" ? `Analyzing, ${Math.round(game.progress * 100)}%`
    : game.status === "failed" ? game.error
    : game.labeled ? "Labeled"
    : `Ready to label, ${clock(game.seconds)}`;
  return (
    <>
      <strong>{game.name}</strong>
      <span>{state}</span>
    </>
  );
}

function Report({ result }: { result: Result }) {
  const reported = result.table.reduce((sum, r) => sum + r.found + r.false, 0);
  const found = result.table.reduce((sum, r) => sum + r.found, 0);
  const small = result.videos < 8 || result.plays < 100;
  return (
    <div className="report">
      <p className="lead">
        You marked {result.plays} {result.plays === 1 ? "play" : "plays"}, and the app found {found} of
        them{result.recall !== null && ` (${percent(result.recall)}${range(result.recall_range)})`}. It
        reported {reported} {reported === 1 ? "play" : "plays"}, and {found} {found === 1 ? "was" : "were"} right
        {result.precision !== null && ` (${percent(result.precision)}${range(result.precision_range)})`}.
        {result.team_right !== null && ` It named the right team for ${percent(result.team_right)} of the plays it found.`}
      </p>
      {small && (
        <p>
          This is from {result.videos} {result.videos === 1 ? "video" : "videos"}. Aim for at least 8
          videos and 100 plays before you quote it.
        </p>
      )}
      <div className="scroll">
        <table>
          <thead>
            <tr><th>Play</th><th>Found</th><th>Missed</th><th>Wrongly reported</th><th>F1</th></tr>
          </thead>
          <tbody>
            {result.table.map((row) => (
              <tr key={row.play}>
                <th>{PLAY_NAMES[row.play]}</th>
                <td>{row.found}</td>
                <td>{row.missed}</td>
                <td>{row.false}</td>
                <td>{row.f1 === null ? "n/a" : row.f1.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
          {result.average_f1 !== null && (
            <tfoot>
              <tr><th colSpan={4}>Average F1</th><td>{result.average_f1.toFixed(2)}</td></tr>
            </tfoot>
          )}
        </table>
      </div>
      <p className="note">F1 combines missed and wrongly reported plays into one score. 1 is perfect.</p>
    </div>
  );
}

const range = (r: [number, number] | null) =>
  r ? `, likely between ${percent(r[0])} and ${percent(r[1])}` : "";
