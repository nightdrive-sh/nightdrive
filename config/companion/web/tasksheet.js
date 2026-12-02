// The Tasks view's sheets (tasks.js): a new task (its title, project, due and type) and a task opened to be edited
// (its title, due and note, done or not, and the tasks inside it to read). Save sends only what changed, so a field
// edited meanwhile on another device stays as the merge leaves it (docs/hub.md).
import { esc, sheet, toast } from "./api.js";
import { icon } from "./icons.js";
import { add, addDays, data, dueLabel, edit, inside, isoDay, listName } from "./taskdata.js";

const KINDS = [["", "None"], ["bug", "Bug"], ["feature", "Feature"], ["idea", "Idea"]];

// The due's fields: quick days, a date and a time (the time only with a date). value(): "", YYYY-MM-DD or …THH:MM
function duePicker(el, due) {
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

function kindPicker(el, kind) {
  el.innerHTML = KINDS.map(([k, n]) => `<button type="button" data-kind="${k}" class="${k === kind ? "on" : ""}">${n}</button>`).join("");
  el.addEventListener("click", e => {
    const b = e.target.closest("[data-kind]");
    if (!b) return;
    for (const x of el.children) x.classList.toggle("on", x === b);
  });
  return () => el.querySelector(".on")?.dataset.kind || "";
}

const buttons = yes => `<div class="row"><span class="spacer"></span><button class="pill no">Cancel</button>
  <button class="pill main yes">${yes}</button></div>`;

// list: the project it goes in (the view's), else the first; due: the view's day (Today's)
export function openAdd({ list = null, due = null } = {}) {
  if (!data.lists.length) return toast("No projects yet: make one in Tasks on the computer", true);
  const into = list || data.lists.find(l => l.name === "Tasks")?.id || data.lists[0].id;
  const s = sheet(`<div class="row"><span class="sec">New task</span></div>
    <input class="tk-f-title" placeholder="Title" enterkeyhint="done" maxlength="500">
    <label class="tk-f"><span>Project</span><select class="tk-f-list">${data.lists.map(l =>
      `<option value="${esc(l.id)}"${l.id === into ? " selected" : ""}>${esc(l.name)}</option>`).join("")}</select></label>
    <div class="tk-f"><span>Due</span><div class="tk-due-pick"></div></div>
    <div class="tk-f"><span>Type</span><div class="tk-kinds"></div></div>
    ${buttons("Add")}`, { cls: "tk-sheet" });
  const title = s.el.querySelector(".tk-f-title");
  const due$ = duePicker(s.el.querySelector(".tk-due-pick"), due);
  const kind$ = kindPicker(s.el.querySelector(".tk-kinds"), "");
  const go = async () => {
    if (!title.value.trim()) return title.focus();
    const yes = s.el.querySelector(".yes");
    yes.disabled = true;
    try {
      await add({ title: title.value.trim(), list: s.el.querySelector(".tk-f-list").value, due: due$() || null,
                  kind: kind$() });
      s.close();
    } catch (e) {
      yes.disabled = false;
      toast(e.message, true);
    }
  };
  title.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); go(); } });
  s.el.querySelector(".no").onclick = s.close;
  s.el.querySelector(".yes").onclick = go;
  title.focus();
}

function insideList(uid) {
  const kids = inside(uid);
  if (!kids.length) return "";
  return `<div class="tk-f"><span>Inside</span><div class="tk-kids">${kids.map(k =>
    `<div class="tk-kid${k.done ? " done" : ""}">${k.done ? icon("check", 14, 2.5) : '<i class="dot"></i>'}<span>${esc(k.title)}</span>
      ${k.number ? `<em>#${k.number}</em>` : '<em class="tk-new">new</em>'}</div>`).join("")}</div></div>`;
}

export function openEdit(t) {
  const about = [t.number ? `#${t.number}` : "new: gets its number from the computer", listName(t.list),
                 t.kind, t.done && t.completed ? `done ${dueLabel(t.completed).toLowerCase()}` : ""].filter(Boolean);
  const s = sheet(`<div class="row"><span class="sec">Task</span><span class="tk-about">${esc(about.join(" · "))}</span></div>
    <input class="tk-f-title" enterkeyhint="done" maxlength="500" value="${esc(t.title)}">
    <div class="tk-f"><span>Due</span><div class="tk-due-pick"></div></div>
    <label class="tk-f"><span>Note</span><textarea class="tk-f-note" rows="5">${esc(t.note)}</textarea></label>
    ${insideList(t.uid)}
    <div class="row"><button class="pill tk-done">${t.done ? `${icon("check", 16)}<span>Mark not done</span>`
      : `${icon("circle-check-big", 16)}<span>Mark done</span>`}</button>
      <span class="spacer"></span><button class="pill no">Cancel</button><button class="pill main yes">Save</button></div>`,
    { cls: "tk-sheet" });
  const title = s.el.querySelector(".tk-f-title"), note = s.el.querySelector(".tk-f-note");
  const due$ = duePicker(s.el.querySelector(".tk-due-pick"), t.due);
  const save = async (more = {}) => {
    const change = { ...more };
    if (title.value.trim() && title.value.trim() !== t.title) change.title = title.value.trim();
    if (due$() !== (t.due || "")) change.due = due$() || null;
    if (note.value !== (t.note || "")) change.note = note.value;
    s.close();
    if (!Object.keys(change).length) return;
    try { await edit(t.uid, change); } catch (e) { toast(e.message, true); }
  };
  title.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); save(); } });
  s.el.querySelector(".no").onclick = s.close;
  s.el.querySelector(".yes").onclick = () => save();
  // Done from here: the circle's own tap, with the edits so far (the tasks inside it go too, as there)
  s.el.querySelector(".tk-done").onclick = () => save({ done: !t.done });
}
