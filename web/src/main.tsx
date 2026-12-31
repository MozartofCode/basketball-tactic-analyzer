import "@fontsource-variable/sofia-sans";
import "@fontsource-variable/sofia-sans-extra-condensed";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { GamePage } from "./GamePage";
import { Home } from "./Home";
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
      {id ? <GamePage key={id} id={id} /> : <Home />}
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
