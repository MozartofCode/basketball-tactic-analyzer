import { useEffect, useRef, useState, type ComponentProps } from "react";

/**
 * A video with its own button to make it bigger. The browser's full-screen button does nothing
 * where a page isn't allowed to take the screen, such as inside another app's window, so this one
 * fills the window first and takes the whole screen as well when the browser lets it.
 * `clip` names what is playing: a new clip gets a new video, and a big player stays big.
 */
export function Player({ clip, ...video }: ComponentProps<"video"> & { clip?: string | number }) {
  const box = useRef<HTMLDivElement>(null);
  const [big, setBig] = useState(false);

  useEffect(() => {
    if (!big) return;
    const close = () => setBig(false);
    const keys = (e: KeyboardEvent) => e.key === "Escape" && close();
    const left = () => document.fullscreenElement || close(); // Escape or the browser's own way out
    const el = box.current!;
    document.documentElement.style.overflow = "hidden";
    addEventListener("keydown", keys);
    document.addEventListener("fullscreenchange", left);
    return () => {
      el.removeAttribute("popover");
      document.documentElement.style.overflow = "";
      removeEventListener("keydown", keys);
      document.removeEventListener("fullscreenchange", left);
      if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    };
  }, [big]);

  async function toggle() {
    const el = box.current!;
    if (big) return setBig(false);
    setBig(true);
    // Ask for the whole screen, but don't wait long: some windows never answer.
    const asked = el.requestFullscreen?.().catch(() => {});
    await Promise.race([asked, new Promise((done) => setTimeout(done, 150))]);
    if (document.fullscreenElement === el || !el.classList.contains("big")) return;
    // No screen to take, so fill the window. The browser's top layer puts the player over the
    // whole page, whatever it sits inside.
    el.setAttribute("popover", "manual");
    el.showPopover?.();
  }

  return (
    <div ref={box} className={`player${big ? " big" : ""}`}>
      <video key={clip} controlsList="nofullscreen" {...video} />
      <button className="grow" aria-pressed={big} aria-label={big ? "Make the video smaller" : "Make the video bigger"} onClick={toggle}>
        <svg viewBox="0 0 20 20" aria-hidden="true">
          <path d={big ? "M8 3v5H3M12 3v5h5M8 17v-5H3M12 17v-5h5" : "M3 8V3h5M17 8V3h-5M3 12v5h5M17 12v5h-5"} />
        </svg>
      </button>
    </div>
  );
}
