import { useEffect, useRef, useState } from "react";
import { clock, PLAY_NAMES, type Found } from "./api";
import { Diagram } from "./Diagram";
import { Player } from "./Player";

const READS: Record<string, string> = { man: "Man to man", zone: "Zone", switch: "Switch", drop: "Drop", trap: "Trap" };
export const readName = (read: string | null) =>
  read ? (READS[read] ?? read[0].toUpperCase() + read.slice(1)) : "Unclear";

/** Plays from any video as clips to watch: the chosen one plays on top, the next follows it. */
export function Clips({ plays }: { plays: Found[] }) {
  const [at, setAt] = useState<number | null>(null);
  const video = useRef<HTMLVideoElement>(null);
  useEffect(() => setAt(null), [plays]);
  const now = at === null ? null : plays[at];

  function watch(index: number) {
    setAt(index);
    requestAnimationFrame(() => video.current?.scrollIntoView({ block: "center", behavior: "smooth" }));
  }

  return (
    <div className="found">
      {now && (
        <>
          <Player
            clip={now.id}
            ref={video}
            src={`/api/plays/${now.id}/clip`}
            controls
            muted
            playsInline
            autoPlay
            onEnded={() => at! + 1 < plays.length && setAt(at! + 1)}
          />
          <p className="caption" aria-live="polite">
            <b>{PLAY_NAMES[now.play] ?? now.play}</b> · {now.offense} against {now.defense}
            {now.scheme && ` · ${readName(now.scheme)}`}
            {now.coverage && ` · ${readName(now.coverage)}`} ·{" "}
            <a href={`#/${now.game}`}>{now.game_name}</a>
          </p>
        </>
      )}
      <ul>
        {plays.map((p, i) => (
          <li key={p.id}>
            <button
              className="clip"
              aria-pressed={i === at}
              aria-label={`Watch ${PLAY_NAMES[p.play] ?? p.play} by ${p.offense} in ${p.game_name} at ${clock(p.start)}`}
              onClick={() => watch(i)}
            >
              <Diagram paths={p.diagram} />
              <b>{PLAY_NAMES[p.play] ?? p.play}</b>
              <small>{p.offense} · {clock(p.start)}</small>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
