import "@fontsource-variable/sofia-sans";
import "@fontsource-variable/sofia-sans-extra-condensed";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Accuracy } from "./Accuracy";
import { GamePage } from "./GamePage";
import { Home } from "./Home";
import { LabelPage } from "./LabelPage";
import { Training } from "./Training";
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
      <nav>
        <a href="#/">Tactic Analyzer</a>
        {id && <a href="#/">All videos</a>}
      </nav>
      <Page key={id} id={id} />
    </>
  );
}

function Page({ id }: { id: string }) {
  if (!id) return <Home />;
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
