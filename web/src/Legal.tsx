import { useEffect, type ReactNode } from "react";
import { ONLINE } from "./api";

const REPO = "https://github.com/MozartofCode/hoop-lens";
const UPDATED = "January 2, 2027";

function Page({ title, children }: { title: string; children: ReactNode }) {
  useEffect(() => {
    document.title = `${title} | Hoop Lens`;
    return () => void (document.title = "Hoop Lens");
  }, [title]);
  return (
    <main className="legal">
      <h1>{title}</h1>
      <p className="note">Last updated {UPDATED}</p>
      {children}
    </main>
  );
}

const contact = (
  <p>
    Questions or requests: <a href={`${REPO}/issues`}>open an issue on GitHub</a>.
  </p>
);

export function Privacy() {
  return (
    <Page title="Privacy">
      <p className="lead">
        Hoop Lens has no accounts, no ads and no tracking. It does not ask for your name or email.
      </p>
      <h2>Videos You Add</h2>
      <ul>
        {ONLINE ? (
          <>
            <li>
              A video you add is sent to Vercel, the company that hosts this website, and analyzed
              there. The video itself is deleted as soon as the analysis is finished.
            </li>
            <li>
              The clips cut from it can be opened for 24 hours. After that they can't be opened by
              anyone, and their files are deleted the next time somebody adds a video. A video whose
              analysis was never finished is deleted the same way.
            </li>
            <li>
              A video's page has a long, random link, and the list under Your Videos is kept in your
              own browser, not on the server. Your plays are not shown anywhere else on this
              website. Anyone you give the link to can watch the clips, rename the teams, change
              the notes or delete them.
            </li>
          </>
        ) : (
          <>
            <li>A video you add is sent to the computer that runs the app, so it can be analyzed there.</li>
            <li>
              The video and the clips cut from it are deleted automatically 24 hours after you add it,
              while the app is running. Videos you add on the Accuracy page to test the app are the
              exception: they are kept until you delete them there.
            </li>
            <li>
              A video's page has a long, random link, and the list under Your Videos is kept in your own
              browser, not on the server. But the plays found in your video are counted in Ask the Game
              and Coverages, and each play shown there links to its video. So anyone who can use this
              copy of the app can find and watch your clips until they are deleted.
            </li>
          </>
        )}
        <li>
          If you press Share on a play, a drawing of it gets a link of its own: where the players
          moved, the play, and the names you gave the video and the team. It never includes the
          video, and it stays after the video is deleted.
        </li>
        <li>Your videos are not used to train anything and are not shared with anyone.</li>
      </ul>
      <h2>What Your Browser Keeps</h2>
      <p>
        No cookies. The team you last looked at is remembered in this browser tab only, and is
        forgotten when you close it. The links of the videos you added are kept in this browser, so
        you can find them again under Your Videos; a link is dropped when its video is deleted.
      </p>
      <h2>Other Services</h2>
      <ul>
        <li>
          Team logos are loaded from the NBA's logo server (cdn.nba.com). Like any website you load a
          picture from, it sees your IP address and browser type.
        </li>
        <li>
          The server that hosts the app keeps ordinary access logs (time, address requested, IP
          address), as web servers do. They are used only to keep the app running.
        </li>
        <li>No analytics, advertising or social media scripts are loaded.</li>
      </ul>
      <h2>Children</h2>
      <p>The app is not aimed at children under 13 and does not knowingly collect anything from them.</p>
      <h2>Changes and Contact</h2>
      <p>If this page changes, the date at the top changes with it.</p>
      {contact}
    </Page>
  );
}

export function Terms() {
  return (
    <Page title="Terms of Use">
      <p className="lead">By using Hoop Lens you agree to these terms. If you don't, please don't use it.</p>
      <h2>What It Is</h2>
      <p>
        A free, open-source prototype that looks for basketball plays in video. It misses many plays
        and gets some wrong. Don't rely on it for coaching, scouting, betting or any other decision
        that matters.
      </p>
      <h2>Videos You Add</h2>
      <ul>
        <li>Only add videos you have the right to use. You are responsible for what you add.</li>
        <li>Don't add anything unlawful, or anything that shows people who would not expect to be filmed.</li>
        <li>
          You keep every right you have in your videos. The app only analyzes them and shows the
          result{ONLINE
            ? " on the video's own page."
            : ": on the video's own page, and as plays counted and linked in Ask the Game and Coverages, where other people using this copy of the app can see them."}
        </li>
        <li>
          {ONLINE
            ? "Videos aren't kept, so keep your own copy."
            : "Videos are deleted after 24 hours, so keep your own copy. Videos added on the Accuracy page to test the app stay until they are deleted there."}
        </li>
      </ul>
      <h2>Fair Use of the Service</h2>
      <p>
        Don't try to break the app, overload it, or get at other people's videos. Access may be
        limited or removed to keep it working for everyone.
      </p>
      <h2>Names, Logos and Footage</h2>
      <p>
        Hoop Lens is an independent project. It is not affiliated with, sponsored by or endorsed
        by the NBA or any of its teams. Team names and logos are trademarks of their owners and are
        shown only to identify the teams. Example footage comes from the BARD research dataset; see{" "}
        <a href="#/credits">Credits</a>.
      </p>
      <p>
        If you own something shown here and want it removed,{" "}
        <a href={`${REPO}/issues`}>open an issue on GitHub</a> and it will be taken down.
      </p>
      <h2>No Warranty</h2>
      <p>
        The app is provided as it is, without warranty of any kind. To the extent the law allows, its
        authors are not liable for any loss or damage from using it. The software's{" "}
        <a href="https://www.gnu.org/licenses/agpl-3.0.html">license</a> says the same in full.
      </p>
      <h2>Source Code</h2>
      <p>
        The code is free software under the GNU Affero General Public License, version 3 or later.
        You can read, run and change it: <a href={REPO}>{REPO.replace("https://", "")}</a>.
      </p>
      <h2>Changes and Contact</h2>
      <p>These terms may change. The date at the top shows the latest version.</p>
      {contact}
    </Page>
  );
}

export function Credits() {
  return (
    <Page title="Credits and Licenses">
      <p className="lead">Hoop Lens is built on other people's open work. Thank you to all of them.</p>
      <h2>The App</h2>
      <p>
        © 2027 Bertan Berker. Free software under the{" "}
        <a href="https://www.gnu.org/licenses/agpl-3.0.html">GNU AGPL, version 3 or later</a>. Source
        code: <a href={REPO}>{REPO.replace("https://", "")}</a>.
      </p>
      <h2>Example Footage</h2>
      <p>
        Example clips come from{" "}
        <a href="https://huggingface.co/datasets/GabrieleGiudici/BARD">
          BARD: A Basketball Action Recognition Dataset
        </a>{" "}
        by Giudici, Maurino and Zuccolotto, shared under{" "}
        <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. The clips were joined
        into short videos, and player highlights were drawn on them.
      </p>
      <h2>Training Data</h2>
      <ul>
        <li>
          <a href="https://huggingface.co/datasets/koppolusameer/basketball-keypoint-detection-yolov8">Court landmarks</a>{" "}
          and{" "}
          <a href="https://huggingface.co/datasets/koppolusameer/basketball-coco-20260416">players and ball</a>:
          CC BY 4.0, originally from Roboflow.
        </li>
        <li>
          <a href="https://github.com/sealneaward/nba-movement-data">2015-16 NBA movement logs</a>,
          used to train the play model. The rights to the underlying NBA data are unclear, so it
          is used for non-commercial research only and is not redistributed here.
        </li>
      </ul>
      <h2>Software</h2>
      <p>
        Ultralytics YOLO (AGPL-3.0), RF-DETR, Roboflow Trackers, Supervision, PyTorch, OpenCV,
        FFmpeg, PySceneDetect, scikit-learn, NumPy, SciPy, FastAPI, Uvicorn, React and Vite. The
        typeface is Sofia Sans (SIL Open Font License).
      </p>
      <h2>Names and Logos</h2>
      <p>
        Not affiliated with or endorsed by the NBA or any team. Team names and logos belong to their
        owners. Logos are loaded from the NBA's own logo server and are not stored in this project.
      </p>
    </Page>
  );
}

export function Footer() {
  return (
    <footer className="site">
      <nav aria-label="Legal">
        <a href="#/privacy">Privacy</a>
        <a href="#/terms">Terms</a>
        <a href="#/credits">Credits</a>
        <a href={REPO}>GitHub</a>
      </nav>
      <p>© 2027 Bertan Berker. Free and open source. Not affiliated with the NBA or any team.</p>
    </footer>
  );
}
