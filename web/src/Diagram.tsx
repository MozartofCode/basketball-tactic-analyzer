import type { Path } from "./api";

type Point = [number, number];

/** Court feet (basket at x = 5.25) to the drawing: basket on top, seen from above. */
export const place = ([x, y]: Point): Point => [50 - y, x];
const DRIBBLES = new Set(["Ball handler", "Isolation", "Post player", "Receiver"]);

function smooth(points: Point[]): string {
  if (points.length < 2) return "";
  let d = `M${points[0].join(" ")}`;
  for (let i = 1; i < points.length - 1; i++) {
    const [a, b] = [points[i], points[i + 1]];
    d += `Q${a.join(" ")} ${(a[0] + b[0]) / 2} ${(a[1] + b[1]) / 2}`;
  }
  return `${d}L${points[points.length - 1].join(" ")}`;
}

/** Points every `gap` feet along the path. */
function even(points: Point[], gap: number): Point[] {
  const out: Point[] = [points[0]];
  let left = gap;
  for (let i = 1; i < points.length; i++) {
    let [a, b] = [points[i - 1], points[i]];
    let length = Math.hypot(b[0] - a[0], b[1] - a[1]);
    while (length >= left) {
      a = [a[0] + ((b[0] - a[0]) * left) / length, a[1] + ((b[1] - a[1]) * left) / length];
      out.push(a);
      length -= left;
      left = gap;
    }
    left -= length;
  }
  return out;
}

/** The wavy line coaches use for a dribble, straight again near the arrow. */
function wavy(points: Point[]): string {
  const steps = even(points, 0.4);
  if (steps.length < 12) return smooth(points);
  const waved = steps.map((p, i): Point => {
    if (i < 2 || i > steps.length - 5) return p;
    const [a, b] = [steps[i - 2], steps[i + 2]];
    const length = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    const push = Math.sin((i / 6) * 2 * Math.PI) * 0.75;
    return [p[0] - ((b[1] - a[1]) / length) * push, p[1] + ((b[0] - a[0]) / length) * push];
  });
  return `M${waved.map((p) => p.map((v) => v.toFixed(2)).join(" ")).join("L")}`;
}

export function heading(points: Point[], at: number): number {
  const end = points[at];
  for (let i = at - 1; i >= 0; i--) {
    const [dx, dy] = [end[0] - points[i][0], end[1] - points[i][1]];
    if (Math.hypot(dx, dy) > 1.2) return (Math.atan2(dy, dx) * 180) / Math.PI;
  }
  return 90;
}

function Route({ path, order }: { path: Path; order: number }) {
  const points = path.points.map(place);
  const [first, last] = [points[0], points[points.length - 1]];
  const moved = points.some((p) => Math.hypot(p[0] - first[0], p[1] - first[1]) > 2.5);
  const dribble = path.role !== null && DRIBBLES.has(path.role);
  const mark = path.mark === undefined ? null : points[path.mark];
  return (
    <g className={`route route-${order}`}>
      <circle cx={first[0]} cy={first[1]} r="1.5" />
      {moved && <path pathLength={1} d={dribble ? wavy(points) : smooth(points)} />}
      {moved && (
        <path
          d="M-1.9 -1.5L0 0L-1.9 1.5"
          transform={`translate(${last.join(" ")}) rotate(${heading(points, points.length - 1)})`}
        />
      )}
      {mark && (
        <path
          className="mark"
          d={path.role === "Screener" ? "M0 -2.2V2.2" : "M-0.6 -1.8V1.8M0.6 -1.8V1.8"}
          transform={`translate(${mark.join(" ")}) rotate(${heading(points, path.mark!)})`}
        />
      )}
    </g>
  );
}

/** The half court seen from above, basket on top. */
export function Court() {
  return (
    <g className="court">
      <rect x="0" y="0" width="50" height="47" />
      <path d="M17 0V19H33V0M19 19a6 6 0 0 0 12 0M22 4H28M3 0V14A23.75 23.75 0 0 0 47 14V0M19 47a6 6 0 0 1 12 0" />
      <circle cx="25" cy="5.25" r="0.75" />
    </g>
  );
}

/** A play drawn the way coaches draw it, from where the players really moved. */
export function Diagram({ paths }: { paths: Path[] }) {
  const main = paths.filter((p) => p.role);
  return (
    <svg className="diagram" viewBox="-1 -1 52 49" aria-hidden="true">
      <Court />
      {paths
        .filter((p) => !p.role)
        .map((p, i) => {
          const [x, y] = place(p.points[0]);
          return p.offense ? (
            <circle key={i} className="other" cx={x} cy={y} r="1.3" />
          ) : (
            <path key={i} className="other" d={`M${x - 1} ${y - 1}l2 2m0 -2l-2 2`} />
          );
        })}
      {main.map((p, i) => (
        <Route key={i} path={p} order={i} />
      ))}
    </svg>
  );
}
