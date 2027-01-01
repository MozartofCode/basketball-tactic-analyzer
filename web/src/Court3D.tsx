import { useEffect, useRef } from "react";
import type { Path } from "./api";
import { Diagram } from "./Diagram";

type Point = [number, number];
const [HOLD, RUN, REST] = [600, 3400, 1500]; // milliseconds: before, during and after the play
const HAS_BALL = new Set(["Ball handler", "Isolation", "Post player"]);

/** Court feet to a place on the floor, in percent. Matches the drawing in Diagram. */
const spot = ([x, y]: Point): Point => [((51 - y) / 52) * 100, ((x + 1) / 49) * 100];

function along(points: Point[], share: number): Point {
  if (points.length < 2) return points[0];
  const at = Math.min(share * (points.length - 1), points.length - 1.001);
  const [a, b] = [points[Math.floor(at)], points[Math.floor(at) + 1]];
  const part = at - Math.floor(at);
  return [a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part];
}

/** A play on a tilted court: the ten players walk their real paths while the routes are drawn. */
export function Court3D({ paths, onCycle }: { paths: Path[]; onCycle?: () => void }) {
  const scene = useRef<HTMLDivElement>(null);
  const floor = useRef<HTMLDivElement>(null);
  const cycle = useRef(onCycle);
  cycle.current = onCycle;
  const roles = paths.filter((p) => p.role);
  const carrier = roles.find((p) => HAS_BALL.has(p.role!)) ?? roles[0];

  useEffect(() => {
    const board = floor.current!;
    const players = [...board.querySelectorAll<HTMLElement>(".player")];
    const show = (share: number) => {
      board.style.setProperty("--t", share.toFixed(3));
      players.forEach((player, i) => {
        const [left, top] = spot(along(paths[i].points, share));
        player.style.left = `${left}%`;
        player.style.top = `${top}%`;
      });
    };
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return show(1);
    let start = performance.now();
    let frame = requestAnimationFrame(function step(now) {
      const t = Math.min(Math.max((now - start - HOLD) / RUN, 0), 1);
      show(t < 0.5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2);
      if (now - start > HOLD + RUN + REST) {
        start = now;
        cycle.current?.();
      }
      frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [paths]);

  function lean(e: React.PointerEvent) {
    const box = scene.current!.getBoundingClientRect();
    scene.current!.style.setProperty("--px", (((e.clientX - box.left) / box.width - 0.5) * 2).toFixed(2));
    scene.current!.style.setProperty("--py", (((e.clientY - box.top) / box.height - 0.5) * 2).toFixed(2));
  }

  return (
    <div
      className="scene"
      ref={scene}
      aria-hidden="true"
      onPointerMove={lean}
      onPointerLeave={() => scene.current!.removeAttribute("style")}
    >
      <div className="lean">
        <div className="floor" ref={floor}>
          <Diagram paths={paths} />
          <div className="hoop"><i /><b /></div>
          {paths.map((path, i) => {
            const role = roles.indexOf(path);
            const kind = role >= 0 ? `role-${Math.min(role, 1)}` : path.offense ? "mate" : "guard";
            return (
              <div key={i} className={`player ${kind}`}>
                <i />
                {path === carrier && <b />}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
