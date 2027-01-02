import { useEffect, useState, type FormEvent } from "react";
import { askGame, type Reply } from "./api";
import { Clips } from "./Clips";

function decoded(id: string): string {
  try {
    return decodeURIComponent(id);
  } catch {
    return "";
  }
}

/** A question in plain words, answered with a count and the clips behind it. */
export function Ask({ id }: { id: string }) {
  const question = decoded(id);
  const [typed, setTyped] = useState(question);
  const [reply, setReply] = useState<Reply | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    setTyped(question);
    askGame(question).then(
      (found) => {
        if (!current) return;
        setReply(found);
        setError("");
      },
      (e: Error) => current && setError(e.message),
    );
    return () => void (current = false);
  }, [question]);
  useEffect(() => {
    document.title = "Ask the Game | Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, []);

  const go = (text: string) => void (location.hash = text.trim() ? `#/ask/${encodeURIComponent(text.trim())}` : "#/ask");
  function submit(event: FormEvent) {
    event.preventDefault();
    go(typed);
  }
  const most = reply?.table ? Math.max(...reply.table.map((row) => row.count), 1) : 1;

  return (
    <main className="coach ask">
      <header>
        <h1>Ask the Game</h1>
        <p className="lead">Ask about the plays in every video analyzed so far.</p>
      </header>
      <form onSubmit={submit} role="search">
        <input
          aria-label="Your question"
          placeholder="Which team runs the most pick and rolls?"
          maxLength={300}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          autoFocus
        />
        <button className="primary">Ask</button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {reply && reply.examples.length > 0 && (
        <div className="chips" role="group" aria-label="Example questions">
          {reply.examples.map((example) => (
            <button key={example} onClick={() => go(example)}>{example}</button>
          ))}
        </div>
      )}
      {reply && reply.question && (
        <section aria-live="polite" className="report">
          {reply.understood.length > 0 && (
            <p className="chips" aria-label="How the question was read">
              {reply.understood.map((part) => <span key={part}>{part}</span>)}
            </p>
          )}
          <p className="reply">{reply.answer}</p>
          {reply.table && reply.table.length > 0 && (
            <div className="panel">
              <ul className="bars">
                {reply.table.map((row) => (
                  <li key={row.label}>
                    <span>{row.label}</span>
                    <i><b className="bg-ink" style={{ width: `${(row.count / most) * 100}%` }} /></i>
                    <strong>{row.count}</strong>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {reply.plays.length > 0 && <Clips plays={reply.plays} />}
        </section>
      )}
    </main>
  );
}
