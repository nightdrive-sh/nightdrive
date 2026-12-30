// A task's row in the Tasks view as the desktop window draws it (TaskLine.qml, #4198): its status mark, the title alone
// on the top line, and under it its due, its project where the view mixes them, the task it is in, its
// session's state, its tasks inside and Claude's last line or the note's first. The words are Status.js's own.
// The mark follows StatusMark.qml's rules (#4275): a task without a session at work has a ring, which a tap ticks done
// (a done one's check takes it back), so Tasks works as a plain tasks app without Claude; Ready's mark taps to Done,
// as the row's Done does. A turn running and Your turn (the run waits for you) aren't taps: the run isn't through.
// The type's glyph left the mark (#4222's), the chip says the type. A task with tasks inside it has a ring of
// segments, one per task inside, filled green as they are done (SegmentRing.qml, #4279): a tap only once all are done.
import { esc } from "./api.js";
import { busyPill } from "./busypill.js";
import { glyph } from "./glyph.js";
import { acting } from "./taskbusy.js";
import { Kinds, Status } from "./taskstatus.js";

// StatusMark.qml: what its session does, by its glyph and tint
const MARKS = { ready: ["circle-check", "primary"], land: ["git-merge", "primary"], plan: ["list-checks", "primary"],
                working: ["loader-circle", "primary"], failed: ["circle-alert", "danger"],
                permission: ["shield-alert", "caution"], asking: ["message-circle-question", "danger"],
                uncommitted: ["git-commit-horizontal", "caution"], waits: ["hourglass", "dim"],
                background: ["hourglass", "dim"] };

// No session, or one with nothing for the user to act on from it: the ring (StatusMark's bare)
const BARE = ["", "effort", "closed", "stopped"];
// Why a mark that isn't a tap isn't one, said where a pointer can read it
const BUSY = { working: "Claude is at work on it", background: "Claude goes on by itself once what it runs ends",
               replied: "Your turn: the run waits for you",
               done: "Your turn: the run waits for you", asking: "Your turn: the run waits for you",
               permission: "Your turn: the run waits for you", plan: "Its plan waits for you", failed: "Its run failed" };

// SegmentRing.qml's ring as an SVG: one arc per task inside with a gap between them, past 12 a continuous arc of the
// done share; drawn from the top, clockwise. Its colours are the page's (.seg .ok and .rest in tasks.css)
const SEG = { size: 16, stroke: 2.5, gap: 1.6, maxGaps: 12 };
function segments(done, total) {
  const c = SEG.size / 2, r = (SEG.size - SEG.stroke) / 2;
  const at = a => `${(c + r * Math.cos(a)).toFixed(2)} ${(c + r * Math.sin(a)).toFixed(2)}`;
  const arc = (from, to, cls) => to - from >= 2 * Math.PI - 1e-6
    ? `<circle class="${cls}" cx="${c}" cy="${c}" r="${r}"/>`
    : `<path class="${cls}" d="M${at(from)}A${r} ${r} 0 ${to - from > Math.PI ? 1 : 0} 1 ${at(to)}"/>`;
  const top = -Math.PI / 2, full = 2 * Math.PI;
  let parts = "";
  if (total > SEG.maxGaps) {
    const end = top + full * Math.min(done, total) / total;
    if (done < total) parts += arc(end, top + full, "rest");
    if (done > 0) parts += arc(top, end, "ok");
  } else {
    const step = full / total, gap = total > 1 ? SEG.gap / r : 0;
    for (let i = 0; i < total; i++) {
      const from = top + i * step + gap / 2;
      parts += arc(from, from + step - gap, i < done ? "ok" : "rest");
    }
  }
  return `<svg class="seg" viewBox="0 0 ${SEG.size} ${SEG.size}" width="${SEG.size}" height="${SEG.size}">${parts}</svg>`;
}

function mark(t, st, still) {
  const closed = st.kind === "closed" || st.kind === "stopped";
  const bare = !t.shownDone && BARE.includes(st.kind);
  const n = bare && st.inner && st.inner.total > 0 ? st.inner : null;
  const left = n ? n.total - n.done : 0;
  let inner;
  if (n) inner = segments(n.done, n.total);
  else if (t.shownDone) inner = glyph("check", "dim");
  else if (MARKS[st.kind]) inner = glyph(MARKS[st.kind][0], MARKS[st.kind][1] + (st.kind === "working" ? " turn" : ""));
  else if (st.kind === "replied" || st.kind === "done") inner = `<span class="dot"></span>`;
  else inner = `<span class="ring${closed ? " closed" : ""}"></span>`;
  // .tk-tick is the tap: tasks.js and taskpage.js tick the task with it, as with the row's Done (.tk-done)
  const word = t.shownDone ? "Not done" : st.kind === "ready" || st.kind === "land" || st.kind === "waits" ? "Done" : bare && !left ? "Mark done" : "";
  if (word && !still) return `<button class="tk-mark tk-tick" aria-label="${word}" title="${word}">${inner}</button>`;
  const why = left ? (left === 1 ? "1 task inside left" : `${left} tasks inside left`) : BUSY[st.kind] || "";
  return `<span class="tk-mark" aria-hidden="true"${why ? ` title="${esc(why)}"` : ""}>${inner}</span>`;
}

// KindChip.qml: the type's glyph and name in its tint. Kinds.tint picks a theme role from its c: here the roles are
// the page's CSS classes of the same colours
const ROLES = { danger: "danger", primary: "primary", warning: "caution", faint: "dim" };
function kindChip(id) {
  const k = Kinds?.of(id);
  return k ? `<span class="tk-kind ${Kinds.tint(ROLES, id)}">${glyph(k.icon)}${esc(k.label)}</span>` : "";
}

// NumberChip: "#5482", or, for a task added on the phone that no computer has numbered yet, the same pill with three
// softly pulsing dots (#5482), so the row keeps its shape when the number comes. A word ("new") read as a label of
// its own rather than a number on its way. The number fades in once it comes, but only where the dots were drawn.
const pending = new Set();
export function numberChip(t, big) {
  const cls = big ? " big" : "";
  if (!t.number) {
    pending.add(t.id);
    return `<span class="tk-pend${cls}" role="img" aria-label="No number yet" title="Gets its number from the computer"><i></i><i></i><i></i></span>`;
  }
  const came = pending.delete(t.id) ? " came" : "";
  return `<span class="tk-num${cls}${came}">#${t.number}</span>`;
}

// ProjectTag.qml: its own icon in its own colour, then its name
export function projectTag(list) {
  if (!list) return "";
  return `<span class="tk-tag">${glyph(list.icon || "folder", "", list.color ? `color:${list.color}` : "")}${esc(list.name)}</span>`;
}

// The task it is in, where that isn't in the view (Nest.nest): "In #4061 Companion …"
function insideText(p) {
  if (!p) return "";
  const t = p.title.length > 40 ? p.title.slice(0, 39).trim() + "…" : p.title;
  return "In " + (p.number ? "#" + p.number + " " : "") + t;
}

// TaskLine's line of state words: the state, how long it has worked, the count when no chip says it
function what(t, st, chip, now) {
  const label = st.kind === "effort" && chip ? "" : Status.kindLabel(t, st);
  const words = [label, st.kind === "working" || st.kind === "background" ? Status.duration(st.since, now) : "",
                 t.inner?.total && !chip && !Status.saysCount(st) ? `${st.inner.done}/${st.inner.total}` : ""].filter(x => x);
  if (!words.length) return "";
  const tint = st.kind === "asking" ? "danger" : st.kind === "permission" || st.kind === "uncommitted" ? "caution"
             : st.kind !== "effort" && st.kind !== "background" && label ? "primary" : "dim";
  return `<span class="tk-what ${tint}">${esc(words.join("  ·  "))}</span>`;
}

const withDone = new Set();      // the rows last drawn with their Done
// One row. kind: the view's (Status.dueText); showList: the view mixes projects; open: its inner tasks are shown;
// still: drawn where a tap only opens the task (the home's Tasks tile, #4283): its mark isn't a tick, no Done
export function taskRow(t, st, { kind, showList, open, list, now, still }) {
  const due = Status.dueText(t, kind);
  const dueTint = t.overdue ? "danger" : /^Today/.test(t.due_label || "") ? "primary" : "dim";
  const repeats = !!t.repeat && !t.shownDone;
  const inner = st.inner || null;
  const chip = t.nested > 0 && inner && inner.total > 0;
  const second = [
    due ? `<span class="tk-due ${dueTint}">${esc(due)}${repeats ? glyph("repeat") : ""}</span>` : "",
    showList ? projectTag(list) : "",
    t.inside ? `<span class="tk-inside">${esc(insideText(t.inside))}</span>` : "",
  ].filter(x => x);
  const sub = Status.subline(t, st);
  // The number and type follow the state's words, before the inner tasks' chip and the note's line (#4292, #4298):
  // the title has the top line to itself, as the desktop's
  const tail = [
    what({ ...t, inner }, st, chip, now),
    `<span class="tk-ids">${numberChip(t)}${kindChip(t.kind)}</span>`,   // one piece: a line that wraps doesn't part them
    chip ? `<button class="tk-inner${open ? " on" : ""}" aria-label="Tasks inside">${glyph(open ? "chevron-down" : "chevron-right")}${inner.done}/${inner.total}</button>` : "",
    sub ? `<span class="tk-sub">${esc(sub)}</span>` : "",
  ].filter(x => x);
  const line = second.join('<span class="tk-sep">·</span>') + (second.length && tail.length ? '<span class="tk-sep">·</span>' : "") + tail.join("");
  // Pressed, it says how that goes before it leaves (#6199); a row that had no Done gets none for its mark's tap
  const act = !still && acting(t.id, "done"), ready = !still && !t.shownDone && st.kind === "ready";
  if (!still && !act) withDone[ready ? "add" : "delete"](t.id);
  const done = act ? (withDone.has(t.id) ? busyPill(act, "done", "tint tk-done") : "") : ready ? `<button class="pill tint tk-done" aria-label="Done">${glyph("check")}<span>Done</span></button>` : "";
  const flag = t.priority === "high" && !t.shownDone ? glyph("flag", "tk-flag") : "";
  return `<div class="tk-row${t.shownDone ? " done" : ""}${line ? "" : " one"}" style="--depth:${t.depth || 0}" data-uid="${esc(t.id)}">
    ${mark(t, st, still)}
    <div class="tk-body">
      <div class="tk-top"><span class="tk-title">${esc(t.title)}</span>${repeats && !due ? glyph("repeat", "tk-rep") : ""}</div>
      ${line ? `<div class="tk-meta">${line}</div>` : ""}
    </div>${flag}${done}
  </div>`;
}
