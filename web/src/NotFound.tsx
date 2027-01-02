import { useEffect } from "react";

/** A wrong address, or a video that has been deleted. */
export function NotFound({ video = false }: { video?: boolean }) {
  useEffect(() => {
    document.title = "Not Found | Hoop Lens";
    return () => void (document.title = "Hoop Lens");
  }, []);
  return (
    <main className="narrow">
      <h1>{video ? "This Video Is Gone" : "Page Not Found"}</h1>
      <p>
        {video
          ? "It was deleted, or its 24 hours are up. Uploaded videos and their clips are removed a day after they are added."
          : "Nothing lives at this address. Check the link, or start from one of these."}
      </p>
      <p className="share">
        <a className="primary" href="#/analyze">Analyze a video</a>
        <a className="second" href="#/">Go to the home page</a>
      </p>
    </main>
  );
}
