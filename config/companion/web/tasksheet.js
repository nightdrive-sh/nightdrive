// A task's page's sheets (taskpage.js, #4199): its title, its due and its note, each a sheet of its own as the desktop
// page's targets are, or all three under its Edit. Save sends only what changed, so a field edited meanwhile on another
// device stays as the merge leaves it (docs/hub.md). They are drawn as New task's (tasknew.js, #5387; #5483): Cancel
// and Save on the head, above a phone's keyboard as the sheet hangs from the top, the title large and bare, the due a
// chip that opens its choices under it. New task takes the head, the title and the due's fields from here.
import { esc, sheet, toast } from "./api.js";
import { drop, keep, kept } from "./drafts.js";
import { glyph } from "./glyph.js";
import { icon } from "./icons.js";
import { addDays, data, dueLabel, edit, isoDay } from "./taskdata.js";

const SPIN = `<span class="spin">${icon("loader", 16, 2.2)}</span>`;

// The sheet's head: Cancel, its name (and what it is about, a task's #N, under it) and the button that does it
export const sheetHead = (name, yes, about = "") => `<div class="tk-new-head">
    <button type="button" class="pill quiet no">Cancel</button>
    <span class="tk-new-name">${name}${about ? `<span class="tk-about">${esc(about)}</span>` : ""}</span>
    <button type="button" class="pill main yes">${yes}</button></div>`;

// The title, large and bare, growing a line at a time rather than scrolling inside one line; fit() after a value is set
export const titleField = (hint = "") => `<textarea class="tk-new-title" rows="1" placeholder="${hint}" enterkeyhint="done"
    maxlength="500" aria-label="Title"></textarea>`;
export function growing(ta) {
  const fit = () => { ta.style.height = "auto"; ta.style.height = ta.scrollHeight + "px"; };
  ta.addEventListener("input", fit);
  return fit;
}
// A title as one line: the field wraps it, and a pasted line break or run of spaces is one space
export const oneLine = v => v.replace(/\s+/g, " ").trim();

// While a sheet's change is on its way: a spinner and its word on the yes button, nothing typed or picked meanwhile
export function busy(el, on, text, idle) {
  el.classList.toggle("busy", on);
  el.inert = on;
  el.querySelector(".yes").innerHTML = on ? `${SPIN}<span>${esc(text)}</span>` : idle;
}

// The due's fields: quick days, a date and a time (the time only with a date). value(): "", YYYY-MM-DD or …THH:MM
export function duePicker(el, due) {
  const t0 = data.today || isoDay(new Date());
  const quick = [["", "None"], [t0, "Today"], [addDays(t0, 1), "Tomorrow"], [addDays(t0, 7), "Next week"]];
  el.innerHTML = `<div class="tk-quick">${quick.map(([d, n]) => `<button type="button" data-day="${d}">${n}</button>`).join("")}</div>
    <div class="tk-when"><input type="date" class="tk-date" aria-label="Day"><input type="time" class="tk-time" aria-label="Time"></div>`;
  const date = el.querySelector(".tk-date"), time = el.querySelector(".tk-time");
  date.value = due ? due.slice(0, 10) : "";
  time.value = due && due.length > 10 ? due.slice(11, 16) : "";
  const mark = () => {
    time.disabled = !date.value;
    for (const b of el.querySelectorAll("[data-day]")) b.classList.toggle("on", b.dataset.day === date.value);
  };
  el.addEventListener("click", e => {
    const b = e.target.closest("[data-day]");
    if (!b) return;
    date.value = b.dataset.day;
    if (!date.value) time.value = "";
    mark();
  });
  date.addEventListener("input", mark);
  mark();
  return () => !date.value ? "" : date.value + (time.value ? "T" + time.value : "");
}

// The due as a chip (its day in words, or No due) whose tap opens its fields under the chips' row, a quick day folding
// them again. chip and panel are in el; value() as duePicker's
export function dueChip(chip, panel, due) {
  const value = duePicker(panel, due);
  const draw = () => {
    const d = value();
    chip.innerHTML = `${glyph("calendar")}<span>${d ? esc(dueLabel(d)) : "No due"}</span>`;
    chip.classList.toggle("set", !!d);
    chip.classList.toggle("open", !panel.hidden);
  };
  chip.onclick = () => { panel.hidden = !panel.hidden; draw(); };
  panel.addEventListener("click", e => { if (e.target.closest("[data-day]")) panel.hidden = true; draw(); });
  panel.addEventListener("input", draw);
  draw();
  return value;
}

// One field's sheet for a task's page: body is its HTML, change() what it sends (null: nothing). It closes once the change
// is saved, so one that fails leaves what was written, and a tap beside it meanwhile doesn't close it either.
// done(): saved or cancelled; failed(e): its own way with an error
function fieldSheet(t, title, body, read) {
  const s = sheet(`${sheetHead(title, "Save", t.number ? "#" + t.number : "")}${body}`,
                  { cls: "tk-sheet tk-new tk-edit", hold: () => s.el.inert });
  const value = read(s.el);
  const end = () => { value.done?.(); s.close(); };
  const save = async () => {
    if (s.el.inert) return;
    const change = value.change();
    if (!change) return end();
    busy(s.el, true, "Saving…");
    try {
      await edit(t.uid, change);
      end();
    } catch (e) {
      busy(s.el, false, "", "Save");
      if (!value.failed?.(e)) toast(e.message, true);
    }
  };
  s.el.querySelector(".no").onclick = end;
  s.el.querySelector(".yes").onclick = save;
  return { s, save };
}

// The note's field in a sheet, with what the sheet's change needs of it. What is written is kept on the device until it
// is saved or cancelled (drafts.js), and a tap outside the sheet keeps it too. Lines changed elsewhere as well come
// back in both versions to tidy up, as in the desktop's NoteEdit
const noteField = (rows, hint = "") => `<textarea class="tk-f-note" rows="${rows}" placeholder="${hint}" aria-label="Note"></textarea>
    <div class="tk-f-say" hidden></div>`;
function noteEditor(el, t) {
  const ta = el.querySelector(".tk-f-note"), line = el.querySelector(".tk-f-say");
  const say = text => { line.textContent = text; line.hidden = !text; };
  let draft = kept("task", t.uid);
  if (draft?.text === (t.note || "")) draft = null;      // it was saved, only the answer didn't come
  let base = draft?.base ?? (t.note || "");
  // As a value, not inside the tag: the parser would drop a first line break, and an untouched note would be a change
  ta.value = draft?.text ?? base;
  let start = draft ? null : ta.value;     // what the field made of it (\r\n as \n); a draft is always a change
  if (draft) say("What you wrote here before and didn't save.");
  const store = () => keep("task", t.uid, { text: ta.value, base });
  ta.addEventListener("input", store);
  return {
    change: () => ta.value === start ? null : { note: ta.value, note_base: base },
    done: () => drop("task", t.uid),
    failed(e) {
      if (!e.clash) return false;
      base = e.clash.note;
      ta.value = e.clash.merged;
      start = null;
      store();
      say("Changed meanwhile: both versions are here. Tidy up and save.");
      return true;
    },
  };
}

// The title's field in a sheet, holding `title`: Enter saves, as the desktop's ⏎. Returns the field
function titleIn(el, title, save) {
  const ta = el.querySelector(".tk-new-title");
  ta.value = title;
  ta.dataset.start = ta.value;      // what the field made of it, for titleChange
  growing(ta)();
  ta.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); save(); } });
  return ta;
}

// The title the sheet's field sends: only one written there, as one line. Compared with what the field began with, not
// the task's title made one line, so a title of two spaces (the desktop's) isn't sent back by a save of the due alone,
// over a rename made meanwhile elsewhere
function titleChange(el) {
  const ta = el.querySelector(".tk-new-title");
  const v = oneLine(ta.value);
  return v && ta.value !== ta.dataset.start ? v : null;
}

// The due's chip on a row of its own and its fields under it, folded until the chip is tapped
const dueRow = `<div class="tk-chips"><button type="button" class="tk-chip tk-c-due" aria-label="Due"></button></div>
    <div class="tk-panel tk-p-due" hidden></div>`;

// Edit on the page's bar: the title, the due and the note together, as the sheet a tap opened before the page
export function openEdit(t) {
  const { title: was, due: wasDue } = t;        // as the sheet began: the task's object changes as a save is shown
  let due$;
  const { s, save } = fieldSheet(t, "Edit", `${titleField("Title")}${dueRow}${noteField(8, "Note")}`, el => {
    due$ = dueChip(el.querySelector(".tk-c-due"), el.querySelector(".tk-p-due"), t.due);
    const note = noteEditor(el, t);
    return { ...note, change: () => {
      const change = { ...note.change() };
      const title = titleChange(el);
      if (title !== null && title !== was) change.title = title;
      if (due$() !== (wasDue || "")) change.due = due$() || null;
      return Object.keys(change).length ? change : null;
    } };
  });
  titleIn(s.el, was, save);
}

export function openTitle(t) {
  const { s, save } = fieldSheet(t, "Title", titleField("Title"), el => ({ change: () => {
    const v = titleChange(el);
    return v !== null && v !== t.title ? { title: v } : null;
  } }));
  const title = titleIn(s.el, t.title, save);
  title.focus();
  title.setSelectionRange(title.value.length, title.value.length);
}

// The due alone: its fields open at once, as there is nothing else to pick
export function openDue(t) {
  fieldSheet(t, "Due", `<div class="tk-panel tk-p-due"></div>`, el => {
    const due$ = duePicker(el.querySelector(".tk-p-due"), t.due);
    return { change: () => due$() !== (t.due || "") ? { due: due$() || null } : null };
  });
}

// The note as Markdown, as the desktop's NoteEdit writes it
export function openNote(t) {
  const { s } = fieldSheet(t, "Note", noteField(12, "Markdown: - [ ] a box to tick"), el => noteEditor(el, t));
  s.el.querySelector(".tk-f-note").focus();
}
