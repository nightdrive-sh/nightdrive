// "New version available · Reload": the page's files on the computer are newer than this page's (app.js). A pill of its
// own over every view, not in the bar, which a phone's views hide and whose buttons moved it about (#4377). It floats
// (#6129), as the page's toast does: nothing makes room for it or moves as it comes and goes. It lies on the bar at the
// screen's top (#6145), the top bar or a phone's view's head, which begin at the same height everywhere, so its place is
// app.css's alone. It covers some of the bar's buttons while it shows, and nothing of what is under the bar. All of it
// reloads, its words and a finger's miss around it too.
// Not while a sheet is open: what is written in one has no place to be kept in; nor over a phone's side panel. The page
// comes back where it was (returnto.js).
import { beforeReload } from "./notepage.js";
import { goReload } from "./reload.js";

const STUCK_MS = 10000;        // a reload that didn't come (no connection) can be asked for again

let web = null;
const pill = document.createElement("button");
pill.className = "update";
pill.innerHTML = '<span>New version<span class="long"> available</span></span><b>Reload</b>';
pill.hidden = true;
pill.addEventListener("click", async () => {
  if (pill.disabled) return;
  pill.disabled = true;             // one press: a second would find the page on its way, its history at the start
  setTimeout(() => { pill.disabled = false; }, STUCK_MS);
  await beforeReload().catch(() => {});      // what wasn't saved is on the device (notedraft.js)
  await goReload(web);
});
document.body.append(pill);

// on: the state's `web` is another than this page's; version: the state's
export function offer(on, version) {
  web = version;
  pill.hidden = !on;
}
