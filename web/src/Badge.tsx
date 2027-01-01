import { useState } from "react";
import type { Team } from "./nba";

// Logo files dropped into ./logos are used first, before the league's own copies.
const FILES = import.meta.glob<string>("./logos/*.{svg,png,webp}", { eager: true, query: "?url", import: "default" });
const OWN = new Map(
  Object.entries(FILES).map(([path, url]) => [path.split("/").pop()!.split(".")[0].toLowerCase(), url]),
);
// The league's id for each team, which is how its logo server names the files.
const IDS: Record<string, number> = {
  atl: 37, bos: 38, cle: 39, nop: 40, chi: 41, dal: 42, den: 43, gsw: 44, hou: 45, lac: 46,
  lal: 47, mia: 48, mil: 49, min: 50, bkn: 51, nyk: 52, orl: 53, ind: 54, phi: 55, phx: 56,
  por: 57, sac: 58, sas: 59, okc: 60, tor: 61, uta: 62, mem: 63, was: 64, det: 65, cha: 66,
};
const logo = (code: string) =>
  OWN.get(code) ?? `https://cdn.nba.com/logos/nba/16106127${IDS[code]}/global/L/logo.svg`;

/** A team's logo, with its three letters underneath when `label` is set. */
export function Badge({ team, label = false }: { team: Team; label?: boolean }) {
  const [missing, setMissing] = useState(false);
  return (
    <span className="badge">
      {missing ? (
        // Offline, or the logo could not be loaded: a ball in the team's colors.
        <svg viewBox="0 0 100 100" aria-hidden="true">
          <circle cx="50" cy="50" r="48" fill={team.accent} stroke="#fff" strokeWidth="2.5" />
          <circle cx="50" cy="50" r="41" fill={team.color} />
          <path
            d="M9 50H91M50 9V91M22 20Q45 50 22 80M78 20Q55 50 78 80"
            fill="none" stroke="#fff" strokeWidth="1.8" opacity="0.18"
          />
        </svg>
      ) : (
        <span className="plate">
          <img src={logo(team.code)} alt="" draggable={false} onError={() => setMissing(true)} />
        </span>
      )}
      {label && <b aria-hidden="true">{team.code.toUpperCase()}</b>}
    </span>
  );
}
