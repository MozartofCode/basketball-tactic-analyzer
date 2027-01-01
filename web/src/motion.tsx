import { useEffect, useRef, useState, type ReactNode } from "react";

const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Spread on an element with class "tilt": it leans toward the mouse and a highlight follows it. */
export const tilt = {
  onPointerMove(e: React.PointerEvent<HTMLElement>) {
    if (e.pointerType !== "mouse" || still()) return;
    const el = e.currentTarget;
    const box = el.getBoundingClientRect();
    const [x, y] = [(e.clientX - box.left) / box.width, (e.clientY - box.top) / box.height];
    el.style.setProperty("--ty", `${((x - 0.5) * 14).toFixed(1)}deg`);
    el.style.setProperty("--tx", `${((0.5 - y) * 14).toFixed(1)}deg`);
    el.style.setProperty("--gx", `${(x * 100).toFixed(0)}%`);
    el.style.setProperty("--gy", `${(y * 100).toFixed(0)}%`);
  },
  onPointerLeave(e: React.PointerEvent<HTMLElement>) {
    for (const name of ["--tx", "--ty", "--gx", "--gy"]) e.currentTarget.style.removeProperty(name);
  },
};

/** Fades and lifts its content in the first time it scrolls into view. */
export function Reveal({ children, className = "" }: { children: ReactNode; className?: string }) {
  const el = useRef<HTMLElement>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const watcher = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        setSeen(true);
        watcher.disconnect();
      },
      { threshold: 0.15 },
    );
    watcher.observe(el.current!);
    return () => watcher.disconnect();
  }, []);
  return (
    <section ref={el} className={`reveal${seen ? " in" : ""} ${className}`}>
      {children}
    </section>
  );
}

/** A number that counts up to its value. */
export function Count({ value }: { value: number }) {
  const [shown, setShown] = useState(still() ? value : 0);
  const from = useRef(0);
  useEffect(() => {
    if (still()) return setShown(value);
    const [begin, first] = [performance.now(), from.current];
    let frame = requestAnimationFrame(function step(now) {
      const t = Math.min((now - begin) / 900, 1);
      from.current = Math.round(first + (value - first) * (1 - (1 - t) ** 3));
      setShown(from.current);
      if (t < 1) frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return <>{shown}</>;
}

/** Sets --i on each child of a list so its entrance can be staggered. */
export const order = (i: number) => ({ "--i": i }) as React.CSSProperties;
