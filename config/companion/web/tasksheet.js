// A task's page's sheets (taskpage.js, #4199): its title, its due and its note, each a sheet of its own as the desktop
// page's targets are, or all three under its Edit. Save sends only what changed, so a field edited meanwhile on another
// device stays as the merge leaves it (docs/hub.md). A new task's sheet is tasknew.js, with the due's fields from here.
import { esc, sheet, toast } from "./api.js";
import { drop, keep, kept } from "./drafts.js";
import { addDays, data, edit, isoDay } from "./taskdata.js";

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

const buttons = yes => `<div class="row"><span class="spacer"></span><button class="pill no">Cancel</button>
  <button class="pill main yes">${yes}</button></div>`;

// One field's sheet for a task's page: body is its HTML, change() what it sends (null: nothing). It closes once the change
// is saved, so one that fails leaves what was written. done(): saved or cancelled; failed(e): its own way with an error
function fieldSheet(t, title, body, read) {
  const s = sheet(`<div class="row"><span class="sec">${title}</span><span class="tk-about">${t.number ? "#" + t.number : ""}</span></div>
    ${body}${buttons("Save")}`, { cls: "tk-sheet" });
  const value = read(s.el), yes = s.el.querySelector(".yes");
  const end = () => { value.done?.(); s.close(); };
  const save = async () => {
    if (yes.disabled) return;
    const change = value.change();
    if (!change) return end();
    yes.disabled = s.el.inert = true;     // nothing typed into what is on its way
    try {
      await edit(t.uid, change);
      end();
    } catch (e) {
      yes.disabled = s.el.inert = false;
      if (!value.failed?.(e)) toast(e.message, true);
    }
  };
  s.el.querySelector(".no").onclick = end;
  yes.onclick = save;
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

// Edit on the page's bar: the title, the due and the note together, as the sheet a tap opened before the page
export function openEdit(t) {
  const { title: was, due: wasDue } = t;        // as the sheet began: the task's object changes as a save is shown
  const { s, save } = fieldSheet(t, "Edit", `<input class="tk-f-title" enterkeyhint="done" maxlength="500" value="${esc(t.title)}">
    <div class="tk-f"><span>Due</span><div class="tk-due-pick"></div></div>
    <div class="tk-f"><span>Note</span>${noteField(8)}</div>`, el => {
    const due$ = duePicker(el.querySelector(".tk-due-pick"), t.due);
    const note = noteEditor(el, t);
    return { ...note, change: () => {
      const change = { ...note.change() };
      const title = el.querySelector(".tk-f-title").value.trim();
      if (title && title !== was) change.title = title;
      if (due$() !== (wasDue || "")) change.due = due$() || null;
      return Object.keys(change).length ? change : null;
    } };
  });
  s.el.querySelector(".tk-f-title").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); save(); } });
}

export function openTitle(t) {
  const { s, save } = fieldSheet(t, "Title", `<input class="tk-f-title" enterkeyhint="done" maxlength="500" value="${esc(t.title)}">`,
    el => ({ change: () => {
      const v = el.querySelector(".tk-f-title").value.trim();
      return v && v !== t.title ? { title: v } : null;
    } }));
  const title = s.el.querySelector(".tk-f-title");
  title.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); save(); } });
  title.focus();
}

export function openDue(t) {
  fieldSheet(t, "Due", `<div class="tk-due-pick"></div>`, el => {
    const due$ = duePicker(el.querySelector(".tk-due-pick"), t.due);
    return { change: () => due$() !== (t.due || "") ? { due: due$() || null } : null };
  });
}

// The note as Markdown, as the desktop's NoteEdit writes it
export function openNote(t) {
  const { s } = fieldSheet(t, "Note", noteField(12, "Markdown: - [ ] a box to tick"), el => noteEditor(el, t));
  s.el.querySelector(".tk-f-note").focus();
}
