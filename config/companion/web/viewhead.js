// A phone's views without the top bar (#4220): deeper than the home (Sessions, Tasks and a task's page) the bar
// hides on a phone (app.css), so its content gets the room. What the bar gave there comes to the view's own head:
// ← home (as the bar's, and the swipe from the left edge as before) and a small dot for the connection (green; red
// when the computer has gone, as the bar's beside its name). Both are shown on a phone only: on an iPad the bar
// stays, with its own.
// Sessions has no head of its own (its tiles fill the column), so it gets one here, over the tiles or the snapshot.
import { toast } from "./api.js";
import { icon } from "./icons.js";
import { goHome } from "./home.js";

// ← for a view's head: inner is the view's own chevron (Tasks draws with its glyphs, the rest with icons.js)
export function homeButton(inner = icon("chevron-left", 22)) {
  return `<button class="vh-home af-back" aria-label="Home">${inner}</button>`;
}

// The connection's dot, coloured by body.offline (app.js), so it follows without a redraw
export function linkMark() {
  return '<i class="link vh-link" aria-hidden="true"></i>';
}

// A view's sync that needs a look (#4432): a phone's head has no line under the name for it (viewhead.css), so the dot
// says it instead, amber (red for an error, as the computer gone), and a tap on it gives the words. why "": the plain dot.
// On an iPad the dot isn't shown and the line under the name says it.
export function linkTrouble(root, why, bad = false) {
  const dot = root.querySelector(".vh-link");
  if (!dot || (dot.dataset.why || "") === why && dot.classList.contains("bad") === (!!why && bad)) return;
  dot.classList.toggle("trouble", !!why && !bad);
  dot.classList.toggle("bad", !!why && bad);
  if (why) {
    dot.dataset.why = why;
    dot.setAttribute("role", "button");
    dot.setAttribute("aria-label", why);
    dot.removeAttribute("aria-hidden");
  } else {
    delete dot.dataset.why;
    dot.removeAttribute("role");
    dot.removeAttribute("aria-label");
    dot.setAttribute("aria-hidden", "true");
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
  const dot = e.target.closest(".vh-link[data-why]");
  if (dot) toast(dot.dataset.why, dot.classList.contains("bad"));
});
