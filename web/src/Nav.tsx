/** The bar at the top of every page. `id` is the page's address, the part after "#/". */
export function Nav({ id }: { id: string | null }) {
  const at = id === null ? "" : id === "" ? "home" : id.split("/")[0];
  const here = (page: string) => (at === page ? "page" : undefined);
  return (
    <header className="topbar">
      <nav aria-label="Main">
        <a className="brand" href="#/" aria-label="Hoop Lens, home">
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4.5 4.5l7 7M11.5 4.5l-7 7" /></svg>
          <b>Hoop Lens</b>
        </a>
        <ul>
          <li><a href="#/" aria-current={here("home")}>Home</a></li>
          <li><a href="#/teams" aria-current={here("teams")}>Teams</a></li>
        </ul>
        <a className="primary" href="#/analyze" aria-current={here("analyze")}>
          <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 13V3M6 7l4-4 4 4M3 13v4h14v-4" /></svg>
          <span>Analyze<span> a video</span></span>
        </a>
      </nav>
    </header>
  );
}
