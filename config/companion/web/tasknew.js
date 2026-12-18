// The New task sheet (#5387), drawn as the desktop's NewTaskPrompt: the title first and large, Cancel and Add on the
// sheet's head, so they stay above a phone's keyboard, and what else a task gets as one row of chips under the title:
// its due (the view's day, as the window's), its project (the view's, a native picker), its type and Picture. The due
// and the type open their choices under the row; the rest of the sheet stays as it was. Pictures (#4416) show as
// thumbnails under it and go once the task is added.
// Adding answers in a moment on a quiet computer, but the computer's `tasks add` waits for Tasks' lock and its
// signals, and the app's own copy for its sync: so Add says so at once (a spinner, "Adding…", then each picture), the
// sheet takes nothing more meanwhile, and once it closes a toast says where the task went, as the view in front may not
// show it (Needs you, another project).
import { esc, sheet, toast } from "./api.js";
import { glyph } from "./glyph.js";
import { icon } from "./icons.js";
import { add, attach, data, dueLabel, listName } from "./taskdata.js";
import { Kinds } from "./taskstatus.js";
import { picturePicker } from "./taskpics.js";
import { duePicker } from "./tasksheet.js";

// Kinds.tint's theme roles as the page's classes of the same colours (taskrow.js's kindChip)
const ROLES = { danger: "danger", primary: "primary", warning: "caution", faint: "dim" };
const KINDS = Kinds?.all || [{ id: "bug", label: "Bug", icon: "bug" }, { id: "feature", label: "Feature", icon: "blocks" },
  { id: "idea", label: "Idea", icon: "lightbulb" }];
const tint = id => Kinds ? Kinds.tint(ROLES, id) : "";
const SPIN = `<span class="spin">${icon("loader", 16, 2.2)}</span>`;

const chip = (cls, inner, label) => `<button type="button" class="tk-chip ${cls}" aria-label="${label}">${inner}</button>`;

// list: the project it goes in (the view's), else Tasks or the first; due: the view's day (Today's); parent: the task
// it goes in (a task's page's Add a task inside), whose project it takes
export function openAdd({ list = null, due = null, parent = null } = {}) {
  if (!data.lists.length) return toast("No projects yet: make one in Tasks on the computer", true);
  const into = list || data.lists.find(l => l.name === "Tasks")?.id || data.lists[0].id;
  const up = parent && data.tasks.find(t => t.uid === parent);
  const s = sheet(`<div class="tk-new-head">
      <button type="button" class="pill quiet no">Cancel</button>
      <span class="tk-new-name">${parent ? "Task inside" : "New task"}</span>
      <button type="button" class="pill main yes">Add</button></div>
    <textarea class="tk-new-title" rows="1" placeholder="What needs doing?" enterkeyhint="done" maxlength="500"
      aria-label="Title"></textarea>
    <div class="tk-chips">
      ${chip("tk-c-due", "", "Due")}
      ${up ? `<span class="tk-chip tk-c-in">${glyph("corner-down-right")}<span>${esc(up.number ? "#" + up.number : up.title)}</span></span>`
        : `<label class="tk-chip tk-c-list"><span class="tk-c-face"></span>
          <select aria-label="Project">${data.lists.map(l =>
            `<option value="${esc(l.id)}"${l.id === into ? " selected" : ""}>${esc(l.name)}</option>`).join("")}</select></label>`}
      ${chip("tk-c-kind", "", "Type")}
      ${chip("tk-c-pic", `${glyph("image-plus")}<span>Picture</span>`, "Add a picture")}
    </div>
    <div class="tk-panel tk-p-due" hidden></div>
    <div class="tk-panel tk-p-kind" hidden>${[["", "None", "circle-off"], ...KINDS.map(k => [k.id, k.label, k.icon])].map(([id, n, g]) =>
      `<button type="button" data-kind="${id}" class="${tint(id)}">${glyph(g)}<span>${n}</span></button>`).join("")}</div>
    <div class="tk-f-pics"></div>`, { cls: "tk-sheet tk-new", onClose: () => pics.free(),
                    hold: () => el.inert });     // adding: a tap beside it can't drop what a failed add gives back
  const el = s.el, $ = q => el.querySelector(q);
  const title = $(".tk-new-title"), yes = $(".yes"), select = $(".tk-c-list select");
  const duePanel = $(".tk-p-due"), kindPanel = $(".tk-p-kind");
  const due$ = duePicker(duePanel, due);
  const pics = picturePicker($(".tk-f-pics"), el, $(".tk-c-pic"));
  let kind = "";

  // The chips say what the task will get: the due in words, the project with its own icon and colour, the type's
  // glyph in its tint; one left as it is reads dim
  const draw = () => {
    const d = due$();
    $(".tk-c-due").innerHTML = `${glyph("calendar")}<span>${d ? esc(dueLabel(d)) : "No due"}</span>`;
    $(".tk-c-due").classList.toggle("set", !!d);
    if (select) {
      const l = data.lists.find(x => x.id === select.value);
      $(".tk-c-face").innerHTML = `${glyph(l?.icon || "folder", "", l?.color ? `color:${l.color}` : "")}<span>${esc(listName(select.value))}</span>`;
    }
    const k = KINDS.find(x => x.id === kind);
    $(".tk-c-kind").innerHTML = k ? `${glyph(k.icon, tint(k.id))}<span>${esc(k.label)}</span>` : `${glyph("shapes")}<span>Type</span>`;
    $(".tk-c-kind").classList.toggle("set", !!k);
    for (const b of kindPanel.children) b.classList.toggle("on", b.dataset.kind === kind);
    $(".tk-c-due").classList.toggle("open", !duePanel.hidden);
    $(".tk-c-kind").classList.toggle("open", !kindPanel.hidden);
  };
  // One panel at a time, its chip again folds it
  const toggle = panel => {
    const show = panel.hidden;
    duePanel.hidden = kindPanel.hidden = true;
    panel.hidden = !show;
    draw();
  };
  $(".tk-c-due").onclick = () => toggle(duePanel);
  $(".tk-c-kind").onclick = () => toggle(kindPanel);
  // A quick day is the whole answer, so it folds the panel; a date or a time typed keeps it open for the other
  duePanel.addEventListener("click", e => { if (e.target.closest("[data-day]")) { duePanel.hidden = true; } draw(); });
  duePanel.addEventListener("input", draw);
  kindPanel.addEventListener("click", e => {
    const b = e.target.closest("[data-kind]");
    if (!b) return;
    kind = b.dataset.kind;
    kindPanel.hidden = true;
    draw();
  });
  select?.addEventListener("change", draw);
  // The title grows with what is written, a line at a time, rather than scrolling inside one line
  const fit = () => { title.style.height = "auto"; title.style.height = title.scrollHeight + "px"; };
  title.addEventListener("input", fit);

  const busy = (on, text = "Adding…") => {
    el.classList.toggle("busy", on);
    el.inert = on;          // nothing typed or picked into what is on its way
    yes.innerHTML = on ? `${SPIN}<span>${esc(text)}</span>` : "Add";
  };
  const go = async () => {
    if (el.inert) return;
    const name = title.value.replace(/\s+/g, " ").trim();
    if (!name) return title.focus();
    if (pics.busy()) return toast("A picture is still being made ready");
    busy(true);
    let task;
    try {
      task = await add({ title: name, list: select ? select.value : up?.list || into, due: due$() || null, kind,
                         ...(parent ? { parent } : {}) });
    } catch (e) {
      busy(false);
      return toast(e.message, true);
    }
    // The task is there: its pictures one at a time (each a body of its own, a few MB), what failed said after
    const list = pics.list(), failed = [];
    for (const [i, p] of list.entries()) {
      busy(true, `Picture ${i + 1}/${list.length}…`);
      try { await attach(task.uid, p); } catch (e) { failed.push(e.message); }
    }
    s.close();
    if (failed.length) return toast(`Added, but ${failed.length === list.length ? "its pictures weren't" :
                                     `${failed.length} of its pictures weren't`} attached: ${failed[0]}`, true);
    toast(parent ? "Added inside" : `Added to ${listName(task.list || (select ? select.value : into))}`);
  };
  // Enter adds: a title is one line (the field wraps it), as the desktop's ⏎
  title.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); go(); } });
  $(".no").onclick = s.close;
  yes.onclick = go;
  draw();
  title.focus();
}
