import { useEffect, useRef, useState } from "react";
import { clock, getCard, PLAY_NAMES, PLAY_NOTES, type Card, type Path } from "./api";
import { heading, place } from "./Diagram";

type Point = [number, number];

const SIZE = 1080; // a square suits a LinkedIn or Instagram post
const RATE = 5; // points a second in a play's paths
const [INTRO, OUTRO] = [0.7, 1.8]; // seconds held on the first and the last picture
const [LEFT, TOP, FOOT] = [225, 326, 12.6]; // where the court sits and the pixels in a foot
const [INK, FAINT, LINE, GREEN, GREY] = ["#17233c", "#5a6780", "#bfcad4", "#157a4a", "#8a96a8"];
const TEAM = ["#1a6fb0", "#c93030"];
const ROUTE = [INK, "#a01f8b"];
const TITLE = '"Sofia Sans Extra Condensed Variable", "Arial Narrow", sans-serif';
const BODY = '"Sofia Sans Variable", system-ui, sans-serif';
const LINES =
  "M0 0H50V47H0ZM17 0V19H33V0M19 19a6 6 0 0 0 12 0M22 4H28M3 0V14A23.75 23.75 0 0 0 47 14V0M19 47a6 6 0 0 1 12 0";
const LOCAL = ["localhost", "127.0.0.1"].includes(location.hostname);

const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const seconds = (card: Card) =>
  Math.max(...card.diagram.map((p) => (p.from ?? 0) + p.points.length - 1), 1) / RATE;

/** How far along its path a player is `time` seconds into the play, and where that is. */
function spot(path: Path, time: number): { at: number; point: Point } {
  const last = path.points.length - 1;
  const at = Math.min(Math.max(time * RATE - (path.from ?? 0), 0), last);
  const [a, b] = [place(path.points[Math.floor(at)]), place(path.points[Math.min(Math.floor(at) + 1, last)])];
  const mix = at - Math.floor(at);
  return { at, point: [a[0] + (b[0] - a[0]) * mix, a[1] + (b[1] - a[1]) * mix] };
}

function dot(ctx: CanvasRenderingContext2D, [x, y]: Point, radius: number, fill: string) {
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, 2 * Math.PI);
  ctx.fillStyle = fill;
  ctx.fill();
  ctx.lineWidth = 0.35;
  ctx.strokeStyle = "#fff";
  ctx.stroke();
}

function cross(ctx: CanvasRenderingContext2D, [x, y]: Point, size: number) {
  ctx.beginPath();
  ctx.moveTo(x - size, y - size);
  ctx.lineTo(x + size, y + size);
  ctx.moveTo(x + size, y - size);
  ctx.lineTo(x - size, y + size);
  ctx.lineWidth = 0.5;
  ctx.strokeStyle = GREY;
  ctx.stroke();
}

function court(ctx: CanvasRenderingContext2D, card: Card, time: number) {
  ctx.save();
  ctx.translate(LEFT, TOP);
  ctx.scale(FOOT, FOOT);
  ctx.lineCap = ctx.lineJoin = "round";
  ctx.beginPath();
  ctx.rect(-1.5, -1.5, 53, 50);
  ctx.clip();
  ctx.lineWidth = 0.4;
  ctx.strokeStyle = LINE;
  ctx.stroke(new Path2D(LINES));
  dot(ctx, [25, 5.25], 0.75, "#fff");

  const main = card.diagram.filter((p) => p.role);
  for (const path of card.diagram.filter((p) => !p.role)) {
    const { point } = spot(path, time);
    if (path.offense) dot(ctx, point, 1.25, TEAM[card.team]);
    else cross(ctx, point, 1);
  }
  main.forEach((path, i) => {
    const { at, point } = spot(path, time);
    const points = path.points.map(place);
    ctx.strokeStyle = ROUTE[i] ?? INK;
    ctx.lineWidth = 0.75;
    ctx.beginPath();
    ctx.moveTo(...points[0]);
    for (let k = 1; k <= Math.floor(at); k++) ctx.lineTo(...points[k]);
    ctx.lineTo(...point);
    ctx.stroke();
    if (path.mark !== undefined && at >= path.mark) {
      // The bar coaches draw for a screen, or the double bar for a handoff.
      ctx.save();
      ctx.translate(...points[path.mark]);
      ctx.rotate((heading(points, path.mark) * Math.PI) / 180);
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (const x of path.role === "Screener" ? [0] : [-0.6, 0.6]) {
        ctx.moveTo(x, -2.2);
        ctx.lineTo(x, 2.2);
      }
      ctx.stroke();
      ctx.restore();
    }
  });
  main.forEach((path, i) => dot(ctx, spot(path, time).point, 1.75, ROUTE[i] ?? INK));
  ctx.restore();
}

/** Shortens text with an ellipsis until it fits. */
function fit(ctx: CanvasRenderingContext2D, text: string, width: number): string {
  if (ctx.measureText(text).width <= width) return text;
  while (text.length > 1 && ctx.measureText(`${text}…`).width > width) text = text.slice(0, -1);
  return `${text.trimEnd()}…`;
}

function legend(ctx: CanvasRenderingContext2D, card: Card) {
  const items: [string, (x: number, y: number) => void][] = card.diagram
    .filter((p) => p.role)
    .map((p, i) => [p.role!, (x, y) => dot(ctx, [x, y], 11, ROUTE[i] ?? INK)]);
  if (card.diagram.some((p) => !p.role && p.offense)) {
    items.push(["Teammates", (x, y) => dot(ctx, [x, y], 9, TEAM[card.team])]);
  }
  if (card.diagram.some((p) => !p.offense)) {
    items.push(["Defenders", (x, y) => (ctx.save(), ctx.scale(8, 8), cross(ctx, [x / 8, y / 8], 1), ctx.restore())]);
  }
  ctx.font = `600 28px ${BODY}`;
  ctx.textAlign = "left";
  const [mark, gap] = [34, 44];
  const widths = items.map(([label]) => mark + ctx.measureText(label).width);
  let x = (SIZE - widths.reduce((a, b) => a + b, 0) - gap * (items.length - 1)) / 2;
  items.forEach(([label, draw], i) => {
    ctx.lineWidth = 3;
    draw(x + 12, 972);
    ctx.fillStyle = INK;
    ctx.fillText(label, x + mark, 982);
    x += widths[i] + gap;
  });
}

/** One picture of the card, `time` seconds into the play. */
function draw(ctx: CanvasRenderingContext2D, card: Card, time: number) {
  ctx.fillStyle = "#e9eef1";
  ctx.fillRect(0, 0, SIZE, SIZE);
  ctx.fillStyle = "#fff";
  ctx.beginPath();
  ctx.roundRect(36, 36, SIZE - 72, SIZE - 72, 28);
  ctx.fill();

  ctx.textAlign = "left";
  ctx.fillStyle = GREEN;
  ctx.font = `850 36px ${TITLE}`;
  ctx.letterSpacing = "3px";
  ctx.fillText("HOOP LENS", 84, 112);
  ctx.letterSpacing = "0px";
  ctx.textAlign = "right";
  ctx.fillStyle = FAINT;
  ctx.font = `500 26px ${BODY}`;
  ctx.fillText("Found in game video by AI", SIZE - 84, 110);

  ctx.textAlign = "left";
  ctx.fillStyle = INK;
  ctx.font = `850 136px ${TITLE}`;
  ctx.fillText(PLAY_NAMES[card.play] ?? card.play, 80, 232);
  ctx.font = `700 34px ${BODY}`;
  ctx.fillStyle = TEAM[card.team];
  const team = fit(ctx, card.team_name, 380);
  ctx.fillText(team, 84, 282);
  const used = ctx.measureText(team).width;
  ctx.font = `500 34px ${BODY}`;
  ctx.fillStyle = FAINT;
  const at = `  ·  ${clock(card.start)}`;
  const room = SIZE - 168 - used - ctx.measureText(`  ·  ${at}`).width;
  ctx.fillText(`  ·  ${fit(ctx, card.game_name, room)}${at}`, 84 + used, 282);

  court(ctx, card, time);
  legend(ctx, card);
}

function save(blob: Blob, name: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

/** A play as a page of its own: the drawing in motion, with no footage, made to be passed on. */
export function CardPage({ id }: { id: string }) {
  const [card, setCard] = useState<Card | null>(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [recording, setRecording] = useState(false);
  const canvas = useRef<HTMLCanvasElement>(null);
  const began = useRef(0);
  const moving = useRef(false); // a recording moves even when the page otherwise holds still

  useEffect(() => {
    getCard(id).then(setCard, (e: Error) => setError(e.message));
  }, [id]);

  const name = card ? (PLAY_NAMES[card.play] ?? card.play) : "";
  const total = card ? INTRO + seconds(card) + OUTRO : 0;

  useEffect(() => {
    if (!card) return;
    document.title = `${name}: ${card.team_name} | Hoop Lens`;
    let frame = 0;
    let live = true;
    const ctx = canvas.current!.getContext("2d")!;
    const step = (now: number) => {
      if (!live) return;
      const elapsed = still() && !moving.current ? total : ((now - began.current) / 1000) % total;
      draw(ctx, card, Math.min(Math.max(elapsed - INTRO, 0), seconds(card)));
      frame = requestAnimationFrame(step);
    };
    // The card is drawn with the page's fonts, so wait for them.
    Promise.all([`850 136px ${TITLE}`, `600 28px ${BODY}`].map((f) => document.fonts.load(f)))
      .catch(() => {})
      .then(() => {
        began.current = performance.now();
        frame = requestAnimationFrame(step);
      });
    return () => {
      live = false;
      cancelAnimationFrame(frame);
      document.title = "Hoop Lens";
    };
  }, [card]);

  if (!card) {
    return (
      <main className="narrow">
        {error && (
          <>
            <h1>Play Not Found</h1>
            <p className="error" role="alert">{error}</p>
            <a className="primary" href="/">Go to Hoop Lens</a>
          </>
        )}
      </main>
    );
  }

  const file = `hoop-lens-${card.play.replaceAll("_", "-")}`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(location.href);
      setStatus(
        LOCAL
          ? "Link copied. It opens only on this computer until the site is online; the video and image work anywhere."
          : "Link copied.",
      );
    } catch {
      setStatus("Copy the link from the address bar.");
    }
  }

  async function video() {
    const kinds = ["video/mp4;codecs=avc1.42E01E", "video/mp4", "video/webm;codecs=vp9", "video/webm"];
    const kind = window.MediaRecorder && kinds.find((k) => MediaRecorder.isTypeSupported(k));
    if (!kind) return setStatus("This browser can't make the video. Download the image instead.");
    setRecording(true);
    setStatus("Making the video. Keep this tab open for a few seconds.");
    try {
      const recorder = new MediaRecorder(canvas.current!.captureStream(30), {
        mimeType: kind,
        videoBitsPerSecond: 8_000_000,
      });
      const parts: Blob[] = [];
      recorder.ondataavailable = (e) => parts.push(e.data);
      const stopped = new Promise((done) => (recorder.onstop = done));
      moving.current = true;
      began.current = performance.now();
      recorder.start();
      await new Promise((done) => setTimeout(done, total * 1000 - 50));
      recorder.stop();
      await stopped;
      save(new Blob(parts, { type: kind }), `${file}.${kind.includes("mp4") ? "mp4" : "webm"}`);
      setStatus("Video saved to your downloads.");
    } catch {
      setStatus("The video couldn't be made. Download the image instead.");
    } finally {
      moving.current = false;
      setRecording(false);
    }
  }

  function image() {
    const sheet = document.createElement("canvas");
    sheet.width = sheet.height = SIZE;
    draw(sheet.getContext("2d")!, card!, seconds(card!));
    sheet.toBlob((blob) => blob && save(blob, `${file}.png`), "image/png");
    setStatus("Image saved to your downloads.");
  }

  return (
    <main className="cardpage">
      <canvas
        ref={canvas}
        width={SIZE}
        height={SIZE}
        role="img"
        aria-label={`Animated drawing of a ${name.toLowerCase()} by ${card.team_name}, seen from above`}
      />
      <div className="cardside">
        <p className="brand"><a href="/">Hoop Lens</a></p>
        <h1>{name}</h1>
        <p className="where">
          <b className={`team-${card.team}`}>{card.team_name}</b> · {card.game_name} · {clock(card.start)}
        </p>
        <p>{PLAY_NOTES[card.play]}</p>
        <p className="note">
          Drawn from where the players really moved. Hoop Lens found this play in game video by
          itself. It misses many plays and gets some wrong.
        </p>
        <div className="actions">
          <button className="second" onClick={copy}>Copy link</button>
          <button className="second" onClick={video} disabled={recording}>Download video</button>
          <button className="second" onClick={image}>Download image</button>
        </div>
        <p className="status" role="status">{status}</p>
        <a className="primary big" href="/#/analyze">Find the plays in your own video</a>
      </div>
    </main>
  );
}
