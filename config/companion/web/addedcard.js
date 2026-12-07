// The tasks a run or a project manager added, a card in its thread (#4484), as Tasks' AddedCard.qml draws it on the
// desktop (#4481): the thread's line {kind: "added", from: {kind: "added", tasks: [{id, number, title, undo}]}}
// (Tasks' lib/added_card.py) in a task's page (taskthread.js) and a run's own view (detail.js), through threadline.js.
// One task: its #N chip and title, and Open, Do task (while it is open with no session yet: a running one's Do task
// would stop it) and Undo. Several: "15 tasks added · #4466–#4480" and Undo, which takes them all back; folded to that
// line, a tap opens the list, each row opening its task and having its own Do task. A task no longer there (undone,
// thrown away) is struck through, and Undo goes once none is left. Which are there is the Tasks view's data
// (taskdata.js); before it has loaded each counts as there, and the computer says no to what can't be done.
import { esc, post, toast } from "./api.js";
import { glyph } from "./glyph.js";
import { data, load, onTasks } from "./taskdata.js";

const cards = new Map();     // a card's key → its line, to draw it again when the tasks change or a button is pressed
const opened = new Set();    // the keys of the cards of several opened: the views draw their lines anew as they change
let asked = false;           // the Tasks view's data asked for once, for a card drawn before that view was opened

const keyOf = e => "a" + String(e.from.tasks?.[0]?.id || e.text || "").replace(/[^A-Za-z0-9_-]/g, "").slice(0, 60);
const live = n => !data.loaded ? { number: n } : data.tasks.find(t => Number(t.number) === Number(n)) || null;
const canDo = n => { const t = live(n); return !!t && !t.done && !t.session; };

// "#4466–#4480" for a run of numbers, else them all (Tasks' added.numbers)
function range(items) {
  const ns = items.map(a => Number(a.number)).filter(n => n > 0).sort((a, b) => a - b);
  if (ns.length > 2 && ns[ns.length - 1] - ns[0] === ns.length - 1) return `#${ns[0]}–#${ns[ns.length - 1]}`;
  return ns.map(n => `#${n}`).join(", ");
}

const button = (act, g, label, n = 0, tip = label) =>
  `<button class="pill quiet ad-btn" data-act="${act}"${n ? ` data-n="${n}"` : ""} title="${esc(tip)}" aria-label="${esc(tip)}">`
  + `${glyph(g)}<span>${esc(label)}</span></button>`;

export function addedHTML(e) {
  const items = e.from.tasks || [];
  const key = keyOf(e), many = items.length > 1, open = many && opened.has(key);
  cards.set(key, e);
  if (!data.loaded && !asked) { asked = true; load(); }
  const one = items[0] || {}, oneHere = !many && !!live(one.number);
  const undos = items.filter(a => a.undo && live(a.number));
  let head = `${glyph("list-checks", "ad-mark")}`;
  // Several: their words are the fold's button (not the whole card's role: a button's insides are hidden from
  // VoiceOver, and the rows and buttons in it are its own)
  if (many) head += `<span class="ad-fold" role="button" tabindex="0" aria-expanded="${open}"><b>${items.length} tasks added</b>`
    + `<span class="ad-range">${esc(range(items))}</span></span>`;
  else head += `<b>Task added</b>`
    + (one.number ? `<span class="chip">#${one.number}</span>` : "")
    + `<span class="ad-title${oneHere ? "" : " gone"}">${esc(one.title || "")}</span>`;
  let acts = "";
  if (oneHere) acts += button("open", "arrow-right", "Open", one.number, "Open the task");
  if (!many && one.number && canDo(one.number)) acts += button("do", "play", "Do task", one.number, "Start its run");
  if (undos.length) acts += button("undo", "undo", "Undo", 0, many ? `Take back the ${undos.length} tasks still here` : "Take the task back");
  head += `<span class="ad-acts">${acts}</span>`;
  if (many) head += `<span class="fold">${glyph("chevron-down")}</span>`;
  const list = open ? `<div class="ad-list">${items.map(a => {
    const here = !!live(a.number);
    return `<div class="ad-row${here ? "" : " gone"}" data-n="${a.number || 0}">`
      + (a.number ? `<span class="chip">#${a.number}</span>` : "") + `<span class="ad-title">${esc(a.title || "")}</span>`
      + (canDo(a.number) ? button("do", "play", "Do task", a.number, "Start its run") : "") + `</div>`;
  }).join("")}</div>` : "";
  return `<div class="msg from added${many ? " many" : ""}${open ? " open" : ""}" data-added="${key}"`
    + `>`
    + `<div class="from-head">${head}</div>${list}</div>`;
}

// The cards on the page drawn again: the tasks changed, or a button did something
function redraw() {
  for (const el of document.querySelectorAll(".msg.added[data-added]")) {
    const e = cards.get(el.dataset.added);
    if (e) el.outerHTML = addedHTML(e);
  }
}
onTasks(redraw);

function openTask(n) {
  const ev = new CustomEvent("nightdrive:open-task", { detail: { number: Number(n) }, cancelable: true });
  if (window.dispatchEvent(ev)) toast(`#${n} is in Tasks`);
}

async function press(act, n, e) {
  if (act === "open") return openTask(n);
  if (act === "do") {
    if (await post(`/api/tasks/${n}/do`)) toast(`#${n}: its run started`);
  } else if (act === "undo") {
    // Newest first, as each was a change of its own (the desktop's Undo)
    const sids = (e.from.tasks || []).filter(a => a.undo && live(a.number)).map(a => a.undo).reverse();
    if (sids.length && await post("/api/tasks/undo", { sids })) toast(sids.length > 1 ? `${sids.length} tasks undone` : "Undone");
  }
  await load();
}

document.addEventListener("click", ev => {
  const card = ev.target.closest?.(".msg.added[data-added]");
  if (!card) return;
  const e = cards.get(card.dataset.added);
  if (!e) return;
  const b = ev.target.closest("button[data-act]");
  if (b) return press(b.dataset.act, b.dataset.n, e);
  const row = ev.target.closest(".ad-row");
  if (row) { if (!row.classList.contains("gone")) openTask(row.dataset.n); return; }
  const items = e.from.tasks || [];
  if (items.length > 1) {
    const key = card.dataset.added;
    opened.has(key) ? opened.delete(key) : opened.add(key);
    card.outerHTML = addedHTML(e);
  } else if (items[0]?.number && live(items[0].number)) openTask(items[0].number);
});
document.addEventListener("keydown", ev => {
  if (ev.key !== "Enter" && ev.key !== " ") return;
  const fold = ev.target.closest?.(".msg.added .ad-fold");
  if (!fold || ev.target !== fold) return;
  ev.preventDefault();
  fold.click();
});
