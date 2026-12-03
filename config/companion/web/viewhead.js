// A phone's views without the top bar (#4220): deeper than the home (Sessions, Tasks and a task's page) the bar
// hides on a phone (app.css), so its content gets the room. What the bar gave there comes to the view's own head:
// ← home (as the bar's, and the swipe from the left edge as before) and a small dot for the connection (green; red
// when the computer has gone, as the bar's beside its name). Both are shown on a phone only: on an iPad the bar
// stays, with its own.
// Sessions has no head of its own (its tiles fill the column), so it gets one here, over the tiles or the snapshot.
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

const sessions = document.querySelector("section.sessions");
const head = document.createElement("div");
head.className = "vhead vh-sessions";
head.innerHTML = `${homeButton()}<h2>Sessions</h2>${linkMark()}`;
sessions.before(head);

document.addEventListener("click", e => {
  if (e.target.closest(".vh-home")) goHome();
});
