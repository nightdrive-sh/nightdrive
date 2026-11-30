// A task's Done button (#3975, protocol.md › Tasks): on a Tasks run's own view (detail.js) and an Inbox message that
// names its task (inbox.js). A tap marks the task done in Tasks on the computer (`tasks done N`); then it reads Not done,
// and a tap on that takes it back (`tasks undone N`), so a slip is undone where it was made. Whether a task is done
// comes from the computer (GET /api/tasks/N) when the view opens: the window or Claude may have ticked it meanwhile.
import { esc, get, post, toast } from "./api.js";
import { icon } from "./icons.js";

const known = new Map();     // number → done, as the computer said last (or as we made it)

// The button's HTML, or "" until the task's state is known (fetch() first) or when it isn't a task of Tasks'
export function taskButtonHTML(n, cls = "") {
  if (!n || !known.has(n)) return "";
  return known.get(n)
    ? `<button class="pill quiet ${cls}" data-task-done="${esc(n)}" data-to="undone" aria-label="Mark #${esc(n)} not done">${icon("check", 16, 2.2)}<span>Not done</span></button>`
    : `<button class="pill ${cls}" data-task-done="${esc(n)}" data-to="done" aria-label="Mark #${esc(n)} done">${icon("circle-check-big", 16)}<span>Done</span></button>`;
}

// Reads whether task N is done; then() redraws the view that shows its button. A task that isn't there stays unknown.
export async function fetchTask(n, then) {
  if (!n) return;
  try {
    const t = await get(`/api/tasks/${encodeURIComponent(n)}`);
    if (t && typeof t.done === "boolean") { known.set(n, t.done); then?.(); }
  } catch { /* no connection: no button */ }
}

// A tap on a Done or Not done button: true when it was one (the caller's click handler stops there)
export function taskDoneClick(e, then) {
  const b = e.target.closest("button[data-task-done]");
  if (!b) return false;
  const n = Number(b.dataset.taskDone), done = b.dataset.to === "done";
  b.disabled = true;
  post(`/api/tasks/${n}/${done ? "done" : "undone"}`).then(ok => {
    b.disabled = false;
    if (!ok) return;
    known.set(n, done);
    toast(done ? `#${n} is done in Tasks` : `#${n} is open again`);
    then?.();
  });
  return true;
}
