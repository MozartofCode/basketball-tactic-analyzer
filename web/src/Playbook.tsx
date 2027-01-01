import { useEffect, useMemo, useState } from "react";
import { clock, getPlaybook, PLAY_NAMES, sendReply, type Playbook, type Reply } from "./api";
import { Drawing } from "./Card";

const NAME = "hoop-lens-name"; // the first name a player typed, so they are asked once
const named = (play: string) => PLAY_NAMES[play] ?? play;
const people = (replies: Reply[]) => replies.map((r) => r.name).join(", ");

/** Keeps a playbook loaded, and fresh while a coach is waiting for replies. */
export function usePlaybook(id: string | undefined, key = "") {
  const [book, setBook] = useState<Playbook | null>(null);
  const [error, setError] = useState("");
  const load = () => {
    if (id) getPlaybook(id, key).then(setBook, (e: Error) => setError(e.message));
  };
  useEffect(() => {
    load();
    if (!id || !key) return;
    const timer = setInterval(() => document.hidden || load(), 20_000);
    return () => clearInterval(timer);
  }, [id, key]);
  return { book, error, load };
}

/** What the players sent back, for the coach: who opened it, who got each play, what they asked. */
export function Replies({ book }: { book: Playbook }) {
  const replies = book.replies ?? [];
  const opened = replies.filter((r) => r.kind === "open");
  return (
    <div className="replies">
      <p>
        {opened.length === 0 && "Nobody has opened it yet."}
        {opened.length > 0 && (
          <>
            <b>Opened by {opened.length}:</b> {people(opened)}
          </>
        )}
      </p>
      <ol>
        {book.pages.map((page) => {
          const about = replies.filter((r) => r.page === page.id);
          const got = about.filter((r) => r.kind === "got_it");
          const asked = about.filter((r) => r.kind === "question");
          return (
            <li key={page.id}>
              <h3>{named(page.play)} <span>{clock(page.start)}</span></h3>
              <p className={got.length ? "" : "note"}>
                {got.length ? <><b>Got it ({got.length}):</b> {people(got)}</> : "No replies yet."}
              </p>
              {asked.map((r) => (
                <p key={r.id} className="asked"><b>{r.name} asks:</b> {r.text}</p>
              ))}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/** A coach's plays on one link: players step through the drawings and notes and answer each. */
export function PlaybookPage({ id }: { id: string }) {
  const key = useMemo(() => new URLSearchParams(location.search).get("coach") ?? "", []);
  const { book, error } = usePlaybook(id, key);
  const [name, setName] = useState(() => localStorage.getItem(NAME) ?? "");
  const [typed, setTyped] = useState("");
  const [at, setAt] = useState(0);

  useEffect(() => {
    if (book) document.title = `Team Playbook: ${book.title} | Hoop Lens`;
    return () => void (document.title = "Hoop Lens");
  }, [book]);
  useEffect(() => {
    if (book && name && !key) sendReply(id, { name, kind: "open", page: null }).catch(() => {});
  }, [book?.id, name]);

  const count = book?.pages.length ?? 0;
  const go = (to: number) => setAt(Math.min(Math.max(to, 0), count - 1));
  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.key === "ArrowRight") go(at + 1);
      if (e.key === "ArrowLeft") go(at - 1);
    };
    addEventListener("keydown", keys);
    return () => removeEventListener("keydown", keys);
  });

  const page = book?.pages[Math.min(at, count - 1)];
  const card = useMemo(
    () => page && { ...page, id: String(page.id), game_name: book!.title },
    [page?.id],
  );

  if (!book) {
    return (
      <main className="narrow">
        {error && (
          <>
            <p className="error" role="alert">{error}</p>
            <a className="primary" href="/">Go to Hoop Lens</a>
          </>
        )}
      </main>
    );
  }
  if (!key && !name) {
    return (
      <main className="narrow">
        <h1>Team Playbook</h1>
        <p className="lead">
          Your coach shared {count === 1 ? "a play" : `${count} plays`} from {book.title}. Who's watching?
        </p>
        <form
          className="who"
          onSubmit={(e) => {
            e.preventDefault();
            const given = typed.trim();
            if (!given) return;
            localStorage.setItem(NAME, given);
            setName(given);
          }}
        >
          <input
            aria-label="Your first name"
            placeholder="Your first name"
            maxLength={40}
            autoComplete="given-name"
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            required
          />
          <button className="primary">Open the playbook</button>
        </form>
        <p className="note">Only your coach sees your name and your replies.</p>
      </main>
    );
  }

  let swipe = 0;
  return (
    <main className="book">
      <header>
        <p className="kicker">Team Playbook{key && " · Coach view"}</p>
        <h1>{book.title}</h1>
      </header>
      {!page && <p className="note">Your coach hasn't added any plays yet.</p>}
      {page && card && (
        <>
          <div
            className="turn"
            onTouchStart={(e) => (swipe = e.touches[0].clientX)}
            onTouchEnd={(e) => {
              const moved = e.changedTouches[0].clientX - swipe;
              if (Math.abs(moved) > 60) go(at + (moved < 0 ? 1 : -1));
            }}
          >
            <Drawing key={page.id} card={card} />
          </div>
          <nav className="pager" aria-label="Plays">
            <button className="second" onClick={() => go(at - 1)} disabled={at === 0}>Previous</button>
            <span aria-live="polite">Play {at + 1} of {count}</span>
            <button className="second" onClick={() => go(at + 1)} disabled={at >= count - 1}>Next</button>
          </nav>
          {page.note && (
            <blockquote>
              <b>Coach's note</b>
              {page.note}
            </blockquote>
          )}
          {!key && <Answer key={page.id} book={id} page={page.id} name={name} />}
        </>
      )}
      {key && (
        <section className="panel">
          <h2>Replies</h2>
          <Replies book={book} />
        </section>
      )}
      {!key && (
        <p className="note">
          Replying as {name}.{" "}
          <button
            className="quiet"
            onClick={() => {
              localStorage.removeItem(NAME);
              setName("");
            }}
          >
            Not you?
          </button>
        </p>
      )}
    </main>
  );
}

/** A player's two answers to one play: "got it", or a question for the coach. */
function Answer({ book, page, name }: { book: string; page: number; name: string }) {
  const mark = `hoop-lens-got-${book}-${page}`;
  const [got, setGot] = useState(() => localStorage.getItem(mark) === name);
  const [text, setText] = useState("");
  const [status, setStatus] = useState("");
  const [failed, setFailed] = useState(false);

  function send(kind: "got_it" | "question") {
    setFailed(false);
    setStatus("");
    sendReply(book, { name, kind, page, text: kind === "question" ? text : undefined }).then(
      () => {
        if (kind === "got_it") {
          localStorage.setItem(mark, name);
          setGot(true);
        } else {
          setText("");
          setStatus("Question sent to your coach.");
        }
      },
      (e: Error) => {
        setFailed(true);
        setStatus(e.message);
      },
    );
  }

  return (
    <div className="answer">
      <button className="primary" aria-pressed={got} disabled={got} onClick={() => send("got_it")}>
        <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4.5 10.5l3.5 3.5 7.5-8" /></svg>
        {got ? "You got it" : "Got it"}
      </button>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim()) send("question");
        }}
      >
        <input
          aria-label="Question for your coach"
          placeholder="Ask your coach about this play"
          maxLength={500}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button className="second" disabled={!text.trim()}>Ask</button>
      </form>
      <p className={failed ? "error" : "status"} role="status">{status}</p>
    </div>
  );
}
