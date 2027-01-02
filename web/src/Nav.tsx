/** The bar at the top of every page. `id` is the page's address, the part after "#/". */
export function Nav({ id }: { id: string | null }) {
  const at = id === null ? "" : id === "" ? "home" : id.split("/")[0];
  const here = (page: string) => (at === page ? "page" : undefined);
  return (
    <header className="topbar">
      <nav aria-label="Main">
        <a className="brand" href="#/" aria-label="Hoop Lens, home">
          <svg viewBox="0 0 48 48" aria-hidden="true">
            <path d="M10 17v-7h7M31 10h7v7M38 31v7h-7M17 38h-7v-7" />
            <circle cx="24" cy="24" r="8" />
            <path className="seams" d="M24 16v16M16 24h16M19 18c2.5 3.5 2.5 8.5 0 12M29 18c-2.5 3.5-2.5 8.5 0 12" />
          </svg>
          <b>Hoop Lens</b>
        </a>
        <ul>
          <li className="roomy"><a href="#/" aria-current={here("home")}>Home</a></li>
          <li><a href="#/teams" aria-current={here("teams")}>Teams</a></li>
          <li><a href="#/ask" aria-current={here("ask")}>Ask<span className="roomy"> the Game</span></a></li>
          <li><a href="#/coverages" aria-current={here("coverages")}>Coverages</a></li>
        </ul>
        <a className="primary" href="#/analyze" aria-label="Analyze a video" aria-current={here("analyze")}>
          <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 13V3M6 7l4-4 4 4M3 13v4h14v-4" /></svg>
          <span>Analyze<span> a video</span></span>
        </a>
      </nav>
    </header>
  );
}
