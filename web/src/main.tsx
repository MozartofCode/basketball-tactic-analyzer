import "@fontsource-variable/sofia-sans";
import "@fontsource-variable/sofia-sans-extra-condensed";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Accuracy } from "./Accuracy";
import { CardPage } from "./Card";
import { GamePage } from "./GamePage";
import { Landing } from "./Landing";
import { Report } from "./Report";
import { Credits, Footer, Privacy, Terms } from "./Legal";
import { LabelPage } from "./LabelPage";
import { Nav } from "./Nav";
import { PlaybookPage } from "./Playbook";
import { Teams } from "./Teams";
import { Training } from "./Training";
import { Analyze } from "./Videos";
import "./style.css";

const current = () => location.hash.replace(/^#\/?/, "");
/** A shared play has a real address, /play/..., so a pasted link can show a preview. */
const card = location.pathname.match(/^\/play\/([\w-]+)\/?$/)?.[1];
/** So does a team playbook, /playbook/..., which players open from a link. */
const book = location.pathname.match(/^\/playbook\/([\w-]+)\/?$/)?.[1];

function App() {
  const [id, setId] = useState(current);
  useEffect(() => {
    const change = () => {
      if (card || book) return location.replace(`/${location.hash}`); // the other pages live at /
      setId(current());
      scrollTo(0, 0);
    };
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, []);
  return (
    <>
      <Nav id={card || book ? null : id} />
      {card ? <CardPage id={card} /> : book ? <PlaybookPage id={book} /> : <Page key={id.startsWith("teams") ? "teams" : id} id={id} />}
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
  if (id.startsWith("report/")) return <Report id={id.slice("report/".length)} />;
  if (id.startsWith("label/")) return <LabelPage id={id.slice("label/".length)} />;
  return <GamePage id={id} />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
