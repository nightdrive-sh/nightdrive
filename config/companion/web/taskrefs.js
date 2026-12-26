// A task's number in a conversation or a note as a link to the task (#6058), "#6051", as the desktop's Tasks has it: what
// a number is comes from the desktop's own rule (shared/TaskNumber.js), so the two never differ. Used by the lines of a
// task's and a project manager's conversation (threadline.js taskLine), a question over them (question.js) and a task's
// note (tasknote.js); not by a session outside Tasks or Ask Claude, whose conversations have no such links on the desktop.
// Like there, a number no task has is a link too, and a tap says so. The tap is each page's own (refAt).
import { selecting } from "./keepselection.js";

const Rule = await import("./shared/TaskNumber.js").catch(() => null);

// Tags, an escaped character (&#39; is no number) and an address: left as they are
const SKIP = /(<[^>]+>|&#?\w+;|https?:\/\/[^\s<]+)/i;

// html: text already escaped, or markdown()'s. Its numbers as links, outside code, links and buttons
export function linked(html) {
  if (!Rule) return html;
  let inside = 0;
  return html.split(SKIP).map((part, i) => {
    if (i % 2) {
      if (/^<(a|code|pre|button)\b/.test(part)) inside++;
      else if (/^<\/(a|code|pre|button)>/.test(part)) inside = Math.max(0, inside - 1);
      return part;
    }
    return inside ? part : part.replace(Rule.PATTERN, all =>
      `<a class="tp-ref" role="link" tabindex="0" data-number="${all.slice(1)}">${all}</a>`);
  }).join("");
}

// The number of the link a click was on, 0 for none; a drag that selected over it isn't a tap
export function refAt(e) {
  const a = e.target.closest?.(".tp-ref");
  return a && !selecting(a) ? Number(a.dataset.number) : 0;
}

// Whether a session in the state is a Tasks run (taskruns.py PREFIX): a task's or a project manager's conversation
export const isRun = id => String(id || "").startsWith("run-");

// No address of its own, so Enter is asked for here
if (typeof document !== "undefined") document.addEventListener("keydown", e => {
  if (e.key === "Enter" && e.target.matches?.(".tp-ref")) e.target.click();
});
