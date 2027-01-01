import "@fontsource-variable/sofia-sans";
import "@fontsource-variable/sofia-sans-extra-condensed";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Accuracy } from "./Accuracy";
import { GamePage } from "./GamePage";
import { Landing } from "./Landing";
import { Credits, Footer, Privacy, Terms } from "./Legal";
import { LabelPage } from "./LabelPage";
import { Search } from "./Search";
import { Teams } from "./Teams";
import { Training } from "./Training";
import { Analyze } from "./Videos";
import "./style.css";

const current = () => location.hash.replace(/^#\/?/, "");

function App() {
  const [id, setId] = useState(current);
  useEffect(() => {
    const change = () => {
      setId(current());
      scrollTo(0, 0);
    };
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, []);
  return (
    <>
      <nav className="top" aria-label="Main">
        <a className="brand" href="#/">Hoop Lens</a>
        <Search />
        <a className="upload" href="#/analyze" aria-current={id === "analyze" ? "page" : undefined}>
          <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 13V3M6 7l4-4 4 4M3 13v4h14v-4" /></svg>
          Upload
        </a>
      </nav>
      <Page key={id.startsWith("teams") ? "teams" : id} id={id} />
      <Footer />
    </>
  );
}

function Page({ id }: { id: string }) {
  if (!id) return <Landing />;
  if (id === "analyze") return <Analyze />;
  if (id === "teams" || id.startsWith("teams/")) return <Teams code={id.slice("teams/".length)} />;
  if (id === "privacy") return <Privacy />;
  if (id === "terms") return <Terms />;
  if (id === "credits") return <Credits />;
  if (id === "accuracy") return <Accuracy />;
  if (id === "training") return <Training />;
  if (id.startsWith("label/")) return <LabelPage id={id.slice("label/".length)} />;
  return <GamePage id={id} />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
