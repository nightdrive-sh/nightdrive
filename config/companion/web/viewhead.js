// A phone's views without the top bar (#4220): deeper than the home (Sessions, Tasks and a task's page) the bar
// hides on a phone (app.css), so its content gets the room. What the bar gave there comes to the view's own head:
// ← home (as the bar's, and the swipe from the left edge as before). The connection's green dot doesn't: it is in the
// home's Nightdrive badge alone (app.js, #5879), and a head says nothing while all is well. When it isn't, a small
// crossed-out cloud stands after the view's name, and a tap on it says why. Both are shown on a phone only: on an iPad
// the bar stays, with its own.
// Sessions has no head of its own (its tiles fill the column), so it gets one here, over the tiles or the snapshot.
import { store, toast } from "./api.js";
import { icon } from "./icons.js";
import { goHome } from "./home.js";

// ← for a view's head: inner is the view's own chevron (Tasks draws with its glyphs, the rest with icons.js)
export function homeButton(inner = icon("chevron-left", 22)) {
  return `<button class="vh-home af-back" aria-label="Home">${inner}</button>`;
}

// The mark that something is wrong (viewhead.css): shown by body.offline (app.js), the computer gone, so it follows
// without a redraw, and by linkTrouble
export function linkMark() {
  return `<span class="vh-link" role="button" aria-label="No connection">${icon("cloud-off", 20)}</span>`;
}

// A view's sync that needs a look (#4432): a phone's head has no line under the name for it (viewhead.css), so the mark
// shows, amber (red for an error, as the computer gone), and a tap on it gives the words. why "": all is well.
// On an iPad the mark isn't shown and the line under the name says it.
// Every mark in the view is told: Tasks' list, a task's page and a manager's have a head each.
export function linkTrouble(root, why, bad = false) {
  for (const mark of root.querySelectorAll(".vh-link")) {
    if ((mark.dataset.why || "") === why && mark.classList.contains("bad") === (!!why && bad)) continue;
    mark.classList.toggle("trouble", !!why && !bad);
    mark.classList.toggle("bad", !!why && bad);
    mark.setAttribute("aria-label", why || "No connection");
    if (why) mark.dataset.why = why; else delete mark.dataset.why;
  }
}

// The Hub sync's words when it needs a look (Notes' and Inbox's data.sync), "" when all is well
export function syncTrouble(s) {
  if (!s) return "";
  if (s.reach === "noHub") return "No Hub set";
  if (s.reach === "offline") return `Offline${s.pending ? ` · ${s.pending} waiting` : ""}`;
  return s.pending ? `${s.pending} to send` : "";
}

const sessions = document.querySelector("section.sessions");
const head = document.createElement("div");
head.className = "vhead vh-sessions";
head.innerHTML = `${homeButton()}<h2>Sessions</h2>${linkMark()}`;
sessions.before(head);

document.addEventListener("click", e => {
  if (e.target.closest(".vh-home")) goHome();
  const mark = e.target.closest(".vh-link");
  if (!mark) return;
  // Both when both are so: in the app a view's own sync goes through the Hub, whatever the computer does
  const gone = document.body.classList.contains("offline") && `No connection to ${store.state?.host || "the computer"}`;
  const said = [gone, mark.dataset.why].filter(Boolean).join(". ");
  if (said) toast(said, !!gone || mark.classList.contains("bad"));
});
