import "@fontsource-variable/sofia-sans";
import "@fontsource-variable/sofia-sans-extra-condensed";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Accuracy } from "./Accuracy";
import { ONLINE } from "./api";
import { Ask } from "./Ask";
import { CardPage } from "./Card";
import { Defense } from "./Defense";
import { GamePage } from "./GamePage";
import { Landing } from "./Landing";
import { Report } from "./Report";
import { Credits, Footer, Privacy, Terms } from "./Legal";
import { LabelPage } from "./LabelPage";
import { Nav } from "./Nav";
import { NotFound } from "./NotFound";
import { Teams } from "./Teams";
import { Training } from "./Training";
import { Analyze } from "./Videos";
import "./style.css";

const current = () => location.hash.replace(/^#\/?/, "");
/** A shared play has a real address, /play/..., so a pasted link can show a preview. */
const card = location.pathname.match(/^\/play\/([\w-]+)\/?$/)?.[1];

function App() {
  const [id, setId] = useState(current);
  useEffect(() => {
    const change = () => {
      if (card) return location.replace(`/${location.hash}`); // the other pages live at /
      setId(current());
      scrollTo(0, 0);
    };
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, []);
  return (
    <>
      <Nav id={card ? null : id} />
      {card ? <CardPage id={card} /> : <Page key={id.startsWith("teams") ? "teams" : id.startsWith("ask") ? "ask" : id.startsWith("coverages") ? "coverages" : id} id={id} />}
      <Footer />
    </>
  );
}

function Page({ id }: { id: string }) {
  if (!id) return <Landing />;
  if (id === "analyze") return <Analyze />;
  if (id === "teams" || id.startsWith("teams/")) return <Teams code={id.slice("teams/".length).toLowerCase()} />;
  if (id === "ask" || id.startsWith("ask/")) return <Ask id={id.slice("ask/".length)} />;
  if (id === "defense") return <Defense team="" />; // the page's old address
  if (id === "coverages" || id.startsWith("coverages/")) return <Defense team={id.slice("coverages/".length)} />;
  if (id === "privacy") return <Privacy />;
  if (id === "terms") return <Terms />;
  if (id === "credits") return <Credits />;
  if (id === "accuracy") return <Accuracy />;
  if (ONLINE && (id === "training" || id.startsWith("label/"))) return <NotFound />; // for the owner only
  if (id === "training") return <Training />;
  if (id.startsWith("report/")) return <Report id={id.slice("report/".length)} />;
  if (id.startsWith("label/")) return <LabelPage id={id.slice("label/".length)} />;
  if (!/^[\w-]+$/.test(id)) return <NotFound />; // no video's address looks like this
  return <GamePage id={id} />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
