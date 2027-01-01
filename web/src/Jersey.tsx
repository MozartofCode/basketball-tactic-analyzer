import { useEffect, useState } from "react";

/**
 * A team's shirt: filled with the color its players wear in the video, outlined in the color
 * the app draws around them in the clips.
 */
export function Jersey({ game, side }: { game: string; side: 0 | 1 }) {
  const [color, setColor] = useState<string | null>(null);
  useEffect(() => {
    let current = true;
    const picture = new Image();
    picture.onload = () => {
      // The most common color in the middle of the app's sample of the shirt. An average turns
      // a white shirt muddy, because arms and shadows are mixed in.
      const size = 24;
      const sample = document.createElement("canvas");
      sample.width = sample.height = size;
      const ctx = sample.getContext("2d")!;
      const [w, h] = [picture.naturalWidth, picture.naturalHeight];
      ctx.drawImage(picture, w * 0.25, h * 0.2, w * 0.5, h * 0.6, 0, 0, size, size);
      const pixels = ctx.getImageData(0, 0, size, size).data;
      const groups = new Map<number, number[]>();
      for (let at = 0; at < pixels.length; at += 4) {
        const [r, g, b] = [pixels[at], pixels[at + 1], pixels[at + 2]];
        const key = ((r >> 6) << 4) | ((g >> 6) << 2) | (b >> 6);
        const sum = groups.get(key) ?? groups.set(key, [0, 0, 0, 0]).get(key)!;
        [r, g, b, 1].forEach((value, n) => (sum[n] += value));
      }
      const [r, g, b, count] = [...groups.values()].sort((a, b) => b[3] - a[3])[0];
      if (current) setColor(`rgb(${Math.round(r / count)} ${Math.round(g / count)} ${Math.round(b / count)})`);
    };
    picture.src = `/api/games/${game}/jersey/${side}`;
    return () => void (current = false);
  }, [game, side]);
  return (
    <svg className={`jersey team-${side}`} viewBox="0 0 24 24" aria-hidden="true">
      <path
        d="M8 2.5c0 2.2 1.8 4 4 4s4-1.8 4-4h3v4.5c0 1.5 0.8 2.6 2 3.2V21.5H3V10.2c1.2-0.6 2-1.7 2-3.2V2.5z"
        fill={color ?? "currentColor"}
        stroke="currentColor"
        strokeWidth="2"
        strokeLinejoin="round"
      />
    </svg>
  );
}
