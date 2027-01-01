import { useEffect, type ReactNode } from "react";

const REPO = "https://github.com/MozartofCode/basketball-tactic-analyzer";
const UPDATED = "January 1, 2027";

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
        Hoop Lens has no accounts, no ads and no tracking. It does not ask for your email, and asks
        for a first name only when you open a playbook a coach shared with you.
      </p>
      <h2>Videos You Add</h2>
      <ul>
        <li>A video you add is sent to the computer that runs the app, so it can be analyzed there.</li>
        <li>The video and the clips cut from it are deleted automatically 24 hours after you add it.</li>
        <li>
          There is no list of uploads. A video's page can be opened only with its link, which is long
          and random. Anyone you give the link to can watch the clips until they are deleted.
        </li>
        <li>
          If you press Share on a play, a drawing of it gets a link of its own: where the players
          moved, the play, and the names you gave the video and the team. It never includes the
          video, and it stays after the video is deleted.
        </li>
        <li>
          If you share a team playbook from the coach report, the plays you starred get one link:
          their drawings and your notes, never the video. It stays after the video is deleted.
          Players who open it type a first name, and that name and their replies are shown only to
          whoever has your private coach link.
        </li>
        <li>Your videos are not used to train anything and are not shared with anyone.</li>
      </ul>
      <h2>What Your Browser Keeps</h2>
      <p>
        No cookies. The team you last looked at is remembered in this browser tab only, and is
        forgotten when you close it. If you open a team playbook, the first name you type and the
        plays you marked as understood are remembered in your browser, so you are asked only once.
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
        <li>You keep every right you have in your videos. The app only analyzes them and shows you the result.</li>
        <li>Videos are deleted after 24 hours, so keep your own copy.</li>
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
        authors are not liable for any loss or damage from using it. The software's license, linked
        below, says the same in full.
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
          used to train the play model. Not redistributed here.
        </li>
      </ul>
      <h2>Software</h2>
      <p>
        Ultralytics YOLO (AGPL-3.0), RF-DETR, Supervision, PyTorch, OpenCV, PySceneDetect,
        scikit-learn, FastAPI, React and Vite. The typeface is Sofia Sans (SIL Open Font License).
      </p>
      <h2>Names and Logos</h2>
      <p>
        Not affiliated with or endorsed by the NBA or any team. Team names and logos belong to their
        owners and are loaded from the NBA's own logo server.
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
