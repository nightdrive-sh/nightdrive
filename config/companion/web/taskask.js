// The user's Done on a task, as the desktop's (TaskEdits.toggleDone), from the Tasks view (tasks.js) and Today's (todaytask.js):
// what it asks first. Steps of their own not ticked (#4205), and yes ticks them in the same change; then open tasks inside,
// which go with it. First of all, what still waits (#4303): its run's files uncommitted on the computer (live), or the
// task's waiting; yes sends anyway. Resolves to the change to save, or null for no.
import { ask } from "./api.js";
import { inside } from "./taskdata.js";
import { live, Status } from "./taskstatus.js";

export async function askDone(t) {
  const held = Status ? Status.waitsStill({ ...t, uncommitted: live.uncommitted[t.uid] || null }) : [];
  if (held.length && !await ask(`${t.number ? "#" + t.number : "It"} still waits: ${held.join("; ")}. Done anyway?`, "Claude said it is done, but this isn't yet: Done leaves it as it is.", "Done anyway")) return null;
  const todo = (t.steps || []).filter(x => !x.done);
  if (todo.length) {
    const names = todo.slice(0, 3).map(x => x.text).join("; ") + (todo.length > 3 ? ` and ${todo.length - 3} more` : "");
    const n = todo.length === 1 ? "1 step" : `${todo.length} steps`;
    if (!await ask(`${n} not ticked: ${names}. Done?`, `${t.number ? "#" + t.number : "It"} waits for ${todo.length === 1 ? "this step" : "these steps"} of yours: yes ticks ${todo.length === 1 ? "it" : "them"} with the Done.`, todo.length === 1 ? "Done it" : "Done them")) return null;
  }
  const left = inside(t.uid).filter(x => !x.done);
  if (left.length && !await ask("Tasks inside", `"${t.title}" has ${left.length} open task${left.length === 1 ? "" : "s"} inside. Mark ${left.length === 1 ? "it" : "them"} done too?`, "All done")) return null;
  return { done: true, ...(todo.length ? { steps_done: true } : {}), ...(held.length ? { anyway: true } : {}) };
}
