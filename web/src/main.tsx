import "@fontsource-variable/sofia-sans";
import "@fontsource-variable/sofia-sans-extra-condensed";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Accuracy } from "./Accuracy";
import { GamePage } from "./GamePage";
import { Landing } from "./Landing";
import { Credits, Footer, Privacy, Terms } from "./Legal";
import { LabelPage } from "./LabelPage";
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
        <a href="#/teams" aria-current={id.startsWith("teams") ? "page" : undefined}>Teams</a>
        <a className="brand" href="#/" aria-label="Hoop Lens, home">Hoop Lens</a>
        <a href="#/analyze" aria-current={id === "analyze" ? "page" : undefined}>Analyze</a>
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
