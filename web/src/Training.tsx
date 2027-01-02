import { useEffect, useState } from "react";
import { getTraining, type Game } from "./api";

/** Games a person labels so the play model can learn from them. */
export function Training() {
  const [data, setData] = useState<{ games: Game[]; needed: number } | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    getTraining().then(setData, (e: Error) => setError(e.message));
    document.title = "Training | Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, []);
  if (!data) return <main className="home">{error && <p className="error" role="alert">{error}</p>}</main>;
  const { games, needed } = data;
  const done = games.filter((g) => g.labeled).length;
  const next = games.find((g) => !g.labeled);
  return (
    <main className="home">
      <h1>Teach It Real Games</h1>
      <p className="lead">
        Play each video and press a key when you see a play. Skip replays, free throws and fast
        breaks. Many clips have no play at all, and that is useful too. Everything saves as you go.
      </p>
      {games.length === 0 && <p>There are no training videos yet. The README explains how to add them.</p>}
      {games.length > 0 && (
        <p className="count">
          <strong>{done} of {games.length} videos done.</strong>{" "}
          {done < needed
            ? `Retraining needs at least ${needed}, and more is better.`
            : "That's enough to retrain. Every extra video still helps."}
        </p>
      )}
      {next && <a className="primary" href={`#/label/${next.id}`}>{done ? "Label the next video" : "Start labeling"}</a>}
      {games.length > 0 && (
        <section>
          <h2>Training Videos</h2>
          <ul className="games">
            {games.map((g) => (
              <li key={g.id}>
                <a href={`#/label/${g.id}`}>
                  <strong>{g.name}</strong>
                  <span>{g.labeled || g.label_count ? `${g.label_count} marked` : ""}{g.labeled ? ", done" : ""}</span>
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}
