import { useId, useRef, useState } from "react";
import { Badge } from "./Badge";
import { TEAMS, type Team } from "./nba";

/** The team search in the top bar: type, pick with the arrow keys or the mouse, and go. */
export function Search() {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useId();
  const wanted = query.trim().toLowerCase();
  const found = TEAMS.filter((t) => `${t.city} ${t.name} ${t.code}`.toLowerCase().includes(wanted));
  // The first row opens the team select; the rest are teams.
  const rows: { href: string; label: string; team?: Team }[] = [
    { href: "#/teams", label: "Browse all teams" },
    ...found.map((t) => ({ href: `#/teams/${t.code}`, label: `${t.city} ${t.name}`, team: t })),
  ];
  const first = wanted && found.length > 0 ? 1 : 0; // typing aims at the best match
  const active = Math.min(at, rows.length - 1);

  function go(href: string) {
    location.hash = href;
    setQuery("");
    setOpen(false);
    input.current?.blur();
  }

  return (
    <div className="search" role="search" onBlur={(e) => e.currentTarget.contains(e.relatedTarget) || setOpen(false)}>
      <svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5" /><path d="M13 13l4.5 4.5" /></svg>
      <input
        ref={input}
        type="text"
        role="combobox"
        aria-label="Find a team"
        aria-expanded={open}
        aria-controls={list}
        aria-activedescendant={open ? `${list}-${active}` : undefined}
        autoComplete="off"
        placeholder="Find a team"
        value={query}
        onFocus={() => setOpen(true)}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
          setAt(e.target.value.trim() ? 1 : 0);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            setOpen(true);
            setAt((active + (e.key === "ArrowDown" ? 1 : rows.length - 1)) % rows.length);
          } else if (e.key === "Enter" && open) {
            go(rows[wanted && found.length === 0 ? 0 : Math.max(active, first)].href);
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
      />
      {open && (
        <ul id={list} role="listbox" aria-label="Teams">
          {rows.map((row, i) => (
            <li
              key={row.href}
              id={`${list}-${i}`}
              role="option"
              aria-selected={i === active}
              ref={i === active ? (el) => el?.scrollIntoView({ block: "nearest" }) : undefined}
              onMouseDown={(e) => e.preventDefault()}
              onMouseEnter={() => setAt(i)}
              onClick={() => go(row.href)}
            >
              {row.team ? <Badge team={row.team} /> : <span className="all" aria-hidden="true">30</span>}
              {row.label}
              {row.team && <small>{row.team.code.toUpperCase()}</small>}
            </li>
          ))}
          {wanted && found.length === 0 && <li className="none">No team matches "{query.trim()}"</li>}
        </ul>
      )}
    </div>
  );
}
