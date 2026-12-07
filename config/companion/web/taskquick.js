// The Tasks view's Quick tasks (#4493), under Needs you as in the desktop window (QuickList.qml): a notification put
// off with Later and the steps of the user's own, a row each, its title and where it came from under it. They live
// on the computer alone (Tasks' quick.json, GET /api/tasks/live's `quick`, lib/tasklive.py), so the view shows only
// while it answers: in the app with the computer off there is no such row. A tap on a step opens its task's page; a
// notification's thing (a mail, an app's window) is the computer's to open, so here it has only its ✓, which clears it
// as the desktop's does (`tasks quick done`; a step's tick is its task's).
import { esc, post } from "./api.js";
import { glyph } from "./glyph.js";
import { live } from "./taskstatus.js";

// Where it came from, as the desktop's row says it: a step's task, else the app and the notification's first line
function source(r) {
  if (r.kind === "step" && r.task) return `#${r.task.number}  ${r.task.title}`;
  return [r.app, r.body].filter(x => x).join("  ·  ");
}

// The icon of what it came from, kept as it was made (#4518), as the desktop's; one without, its kind's
function icon(r) {
  return (r.icon && glyph(r.icon, "dim")) || glyph(r.kind === "step" ? "list-checks" : "bell", "dim");
}

export function quickHtml(rows) {
  if (!rows.length) return `<div class="tk-empty">Nothing put off. Later on a notification puts it here, and so do the steps a task leaves you.</div>`;
  return rows.map(r => {
    const sub = source(r);
    return `<div class="tk-row tk-quick${sub ? "" : " one"}" style="--depth:0" data-quick="${esc(r.id)}">
      <span class="tk-mark" aria-hidden="true">${icon(r)}</span>
      <div class="tk-body">
        <div class="tk-top"><span class="tk-title">${esc(r.title)}</span></div>
        ${sub ? `<div class="tk-meta"><span class="tk-sub">${esc(sub)}</span></div>` : ""}
      </div>
      <button class="pill tint tk-quick-done" aria-label="Dealt with: clear it">${glyph("check")}</button>
    </div>`;
  }).join("");
}

// Its ✓: gone from the row at once, the computer's answer after (the next look reads it gone, or back if it said no)
export async function clearQuick(id) {
  if (Array.isArray(live.quick)) live.quick = live.quick.filter(r => r.id !== id);
  return post(`/api/tasks/quick/${encodeURIComponent(id)}/done`);
}

// The step's task, for a tap on its row: its number
export function quickTask(id) {
  const r = (live.quick || []).find(x => x.id === id);
  return r && r.kind === "step" && r.task ? Number(r.task.number) : 0;
}
