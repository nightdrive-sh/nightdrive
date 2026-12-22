// The window around the pictures: the sidebar, the header, the keys, moving and deleting with undo, the menus, and the
// demo's own switches in the bottom bar. What it changes is only this page's: a reload brings everything back.
"use strict";
const $ = id => document.getElementById(id), icon = Desk.icon, app = $("app");
let view = "timeline", undo = [], showHidden = false, cut = null;
const q = new URLSearchParams(location.search);

// --- The sidebar ---
const GLYPH = { timeline: "images", Screenshots: "scan", Wallpapers: "wallpaper", trash: "trash-2" };
const nameOf = id => id === "timeline" ? "Timeline" : id === "trash" ? "Trash" : id;
const shownRows = () => ["timeline", ...Lib.folders.filter(f => !f.hidden).map(f => f.name), "Screenshots", "Wallpapers", "trash"];
function sidebar() {
  const row = (id, more = "") => `<div class="row${id === view ? " on" : ""}${more}" data-view="${id}">${icon(GLYPH[id] || "folder", 16)}<span>${nameOf(id)}</span><b>${Lib.view(id).length || ""}</b></div>`;
  const hidden = Lib.folders.filter(f => f.hidden);
  $("rows").innerHTML = row("timeline") + `<div class="sec">Folders<button class="ib" data-act="newfolder" title="New folder  ⌘⇧N">${icon("plus", 14)}</button></div>`
    + Lib.folders.filter(f => !f.hidden).map(f => row(f.name)).join("")
    + (hidden.length ? `<div class="sec fold" data-act="hidden">Hidden ${icon(showHidden ? "chevron-down" : "chevron-right", 13)}</div>` + (showHidden ? hidden.map(f => row(f.name, " dimmed")).join("") : "") : "")
    + `<div class="gap"></div>` + ["Screenshots", "Wallpapers", "trash"].map(i => row(i)).join("");
}

// --- The header: the name, where the page is now, and what the view can do ---
function header() {
  const n = Grid.photos.length, marks = Grid.marks.size, m = Scrub.monthAt();
  $("title").textContent = nameOf(view);
  $("sub").textContent = marks ? `${marks} marked` : !n ? "" : view === "trash" ? "Deleted for good 30 days after they were put here" : Grid.lay && Grid.lay.page === "years" ? Layout.count(n) : `${m ? m.text : ""}  ·  ${Layout.count(n)}`;
}
function actions() {
  const L = Grid.ladder(), marks = Grid.marks.size, b = (act, g, tip, cls = "") => `<button class="hb ${cls}" data-act="${act}" title="${tip}">${icon(g, 18)}</button>`;
  let h = "";
  if (marks) h = view === "trash" ? `<button class="btn big" data-act="restore">${icon("undo-2", 15)}Restore</button>` : b("move", "folder-input", "Move to a folder  M") + b("delete", "trash-2", "Move to Trash  D");
  else if (view === "trash" && Grid.photos.length) h = `<button class="btn big" data-act="restore">${icon("undo-2", 15)}<span>Restore all</span></button><button class="btn big" data-act="empty">${icon("trash-2", 15)}<span>Empty</span></button>`;
  else if (Grid.photos.length) {
    if (view === "Screenshots") h += `<button class="btn big" data-act="empty">${icon("trash-2", 15)}<span>Empty</span></button>`;
    if (Grid.levels) { const at = Math.min(2, Grid.step); h += `<div class="seg" style="--at:${at}">${["Years", "Months", "Days"].map((t, i) => `<button class="${i === at ? "on" : ""}" data-act="level" data-to="${i === 2 ? 3 : i}">${t}</button>`).join("")}</div>`; }
    else h += `<div class="size">${b("smaller", "minus", "Smaller  ⌘−")}<input id="size" type="range" min="0" max="${L.length - 1}" step="1" value="${Grid.step}" title="Size">${b("larger", "plus", "Larger  ⌘+")}</div>`;
  }
  $("actions").innerHTML = h;
}
function show(id) {
  if (Viewer.open) Viewer.close();
  view = id; app.classList.remove("nav");
  Grid.show(Lib.view(id), { trash: id === "trash", step: Grid.levels ? Math.max(3, Grid.step) : id === "timeline" ? Grid.step : Math.max(3, Grid.step) });
  sidebar(); fit(); empty();
}
function empty() {
  const none = !Grid.photos.length; $("empty").style.display = none ? "" : "none";
  const say = { trash: ["Trash is empty", "What you delete waits here for 30 days"], Screenshots: ["No screenshots", "They come here as you take them"] }[view] || ["Nothing here yet", "Drag photos onto the folder in the sidebar"];
  $("empty").innerHTML = `<b>${say[0]}</b>${say[1]}`;
}
function fit() { Scrub.fit(); header(); actions(); }

// --- Changing things: each change says how to take it back ---
let toastTimer = 0;
function toast(text, action) {
  $("toast").innerHTML = `<span>${text}</span>` + (action ? `<button data-act="undo">Undo</button>` : ""); $("toast").classList.add("on");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => $("toast").classList.remove("on"), action ? 7000 : 3000);
}
function refresh() {
  const photos = Lib.view(view), was = Viewer.open && Viewer.p;
  Grid.flowTo(() => {
    const old = Grid.photos, i = old.findIndex(p => p.id === Grid.cur); Grid.photos = photos; Grid.marks.clear();
    if (!photos.some(p => p.id === Grid.cur)) { const left = new Set(photos), next = old.slice(i).find(p => left.has(p)) || photos[photos.length - 1]; Grid.cur = next ? next.id : null; }
  });
  if (was) photos.includes(was) ? Viewer.say() : Viewer.removed(photos);
  sidebar(); fit(); empty();
}
function change(photos, set, words) {
  if (!photos.length) return;
  const before = photos.map(p => [p, p.folder, p.deleted]);
  photos.forEach(set); undo.push(() => before.forEach(([p, f, d]) => { p.folder = f; p.deleted = d; })); refresh(); toast(words, true);
}
const many = a => a.length === 1 ? "1 photo" : `${a.length} photos`;
const picked = () => Viewer.open ? [Viewer.p] : Grid.marks.size ? Grid.photos.filter(p => Grid.marks.has(p.id)) : Grid.photos.filter(p => p.id === Grid.cur && !Grid.lay.page);
function moveTo(photos, to) {
  if (to === "trash") { trash(photos); return; }
  const folder = to === "timeline" ? "" : to; photos = photos.filter(p => p.folder !== folder || p.deleted);
  change(photos, p => { p.folder = folder; p.deleted = undefined; }, `Moved ${many(photos)} to ${folder || "Pictures"}`);
}
function trash(photos) { photos = photos.filter(p => !p.deleted); change(photos, p => { p.deleted = +Lib.TODAY; }, `Moved ${many(photos)} to Trash`); }
function takeBack() { const u = undo.pop(); if (u) { u(); refresh(); toast("Undone"); } }

// --- Menus and questions ---
function menu(x, y, items) {
  const el = $("menu"); el.innerHTML = items.map((i, n) => i ? `<div class="mi${i.danger ? " danger" : ""}" data-n="${n}">${icon(i.glyph, 15)}<span>${i.text}</span><b>${i.key || ""}</b></div>` : "<hr>").join("");
  el.classList.add("on"); const r = app.getBoundingClientRect(), w = el.offsetWidth, h = el.offsetHeight;
  el.style.left = Math.max(8, Math.min(x - r.left, r.width - w - 8)) + "px"; el.style.top = Math.max(8, Math.min(y - r.top, r.height - h - 8)) + "px";
  let at = -1; const rows = [...el.querySelectorAll(".mi")], light = () => rows.forEach((n, i) => n.classList.toggle("on", i === at));
  const run = i => { closeMenu(); items[+rows[i].dataset.n].run(); };
  rows.forEach((n, i) => { n.onpointerenter = () => { at = i; light(); }; n.onclick = () => run(i); });
  menu.key = k => { if (k === "ArrowDown" || k === "j") at = Math.min(rows.length - 1, at + 1); else if (k === "ArrowUp" || k === "k") at = Math.max(0, at - 1); else if (k === "Enter" && at >= 0) return run(at); else if (k === "Escape") return closeMenu(); light(); };
}
function closeMenu() { $("menu").classList.remove("on"); menu.key = null; }
function moveMenu(x, y) {
  const photos = picked(); if (!photos.length) return;
  menu(x, y, [{ glyph: "images", text: "Pictures, no folder", run: () => moveTo(photos, "timeline") }, null, ...Lib.folders.filter(f => !f.hidden).map(f => ({ glyph: "folder", text: f.name, run: () => moveTo(photos, f.name) })), null, { glyph: "wallpaper", text: "Wallpapers", run: () => moveTo(photos, "Wallpapers") }]);
}
function photoMenu(x, y) {
  const photos = picked(), one = photos[0]; if (!one) return;
  if (view === "trash") return menu(x, y, [{ glyph: "undo-2", text: "Restore", run: () => ACT.restore() }]);
  menu(x, y, [{ glyph: "images", text: "Open", key: "⏎", run: () => openPhoto(one) }, { glyph: "folder-input", text: "Move to…", key: "M", run: () => moveMenu(x, y) }, { glyph: "copy", text: "Copy", key: "⌘C", run: () => ACT.copy() },
              { glyph: "external-link", text: "Open in Files", run: () => ACT.files() }, null, { glyph: "trash-2", text: "Move to Trash", key: "D", danger: true, run: () => trash(photos) }]);
}
function folderMenu(name, x, y) {
  const f = Lib.folders.find(k => k.name === name); if (!f) return;
  menu(x, y, [{ glyph: f.hidden ? "eye" : "eye-off", text: f.hidden ? "Show in Photos" : "Hide from Photos", run() { const set = v => { f.hidden = v; if (v && view === name) show("timeline"); else refresh(); }; const was = f.hidden; set(!was); undo.push(() => { f.hidden = was; }); toast(was ? `${name} is back on the timeline` : `${name} is hidden, its photos off the timeline`, true); } },
              { glyph: "external-link", text: "Open in Files", run: () => toast(`~/Pictures/${name} opens in Files`) }]);
}
function ask(question, detail, action, then) {
  $("toast").classList.remove("on");
  $("ask").innerHTML = `<div class="card"><h2>${question}</h2><p>${detail}</p><div><button class="btn big strong" data-yes>${icon("trash-2", 15)}${action}<kbd>⏎</kbd></button><button class="btn big" data-no>Cancel<kbd>Esc</kbd></button></div></div>`;
  $("ask").classList.add("on"); const end = yes => { $("ask").classList.remove("on"); ask.key = null; if (yes) then(); };
  $("ask").onclick = e => { if (e.target.closest("[data-yes]")) end(true); else if (e.target.closest("[data-no]") || e.target === $("ask")) end(false); };
  ask.key = k => { if (k === "Enter") end(true); else if (k === "Escape") end(false); };
}

// --- Dragging photos onto the sidebar. It slides in while something is dragged, if the window has it away ---
const Drag = (() => {
  let started = 0;
  function maybe(e, photosOf) {
    const x0 = e.clientX, y0 = e.clientY; let on = false, photos, to = null; const ghost = $("ghost");
    const mv = f => {
      if (!on) {
        if (Math.hypot(f.clientX - x0, f.clientY - y0) < 7) return;
        photos = photosOf(); if (!photos.length || view === "trash") { up(); return; }
        on = true; started = Date.now(); app.classList.add("dragging"); ghost.innerHTML = photos.length > 1 ? `<b>${photos.length}</b>` : "";
        photos.slice(0, 3).reverse().forEach((p, i, a) => { const c = document.createElement("canvas"), k = 92 / Math.max(p.ar, 1); c.width = 2 * k * p.ar; c.height = 2 * k; const t = Thumbs.now(p).c; c.getContext("2d").drawImage(t, 0, 0, c.width, c.height); c.style.cssText = `width:${k * p.ar}px;height:${k}px;rotate:${(a.length - 1 - i) * 5 - 2}deg`; ghost.prepend(c); });
        ghost.classList.add("on");
      }
      ghost.style.translate = `${f.clientX + 6}px ${f.clientY + 6}px`;
      const row = document.elementsFromPoint(f.clientX, f.clientY).map(n => n.closest && n.closest(".row")).find(Boolean), id = row && row.dataset.view;
      to = id && id !== view && id !== "Screenshots" ? id : null;
      document.querySelectorAll("#rows .row").forEach(n => n.classList.toggle("drop", !!to && n === row)); ghost.classList.toggle("over", !!to);
    };
    const up = () => {
      removeEventListener("pointermove", mv); removeEventListener("pointerup", up); if (!on) return;
      app.classList.remove("dragging"); ghost.classList.add(to ? "into" : "back"); setTimeout(() => { ghost.className = ""; ghost.innerHTML = ""; }, 180);
      document.querySelectorAll("#rows .row.drop").forEach(n => n.classList.remove("drop")); if (to) moveTo(photos, to);
    };
    addEventListener("pointermove", mv); addEventListener("pointerup", up);
  }
  return { maybe, justNow: () => Date.now() - started < 400 };
})();

// --- The grid's pointer ---
function openPhoto(p) { if (view !== "trash") { Grid.marks.clear(); Viewer.openPhoto(p, Grid.photos); } }
const spot = e => { const r = Grid.canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
let anchor = null;
Grid.scroller.addEventListener("pointerdown", e => {
  if (e.button) return; Grid.keys = false; const t = Grid.at(...spot(e)); closeMenu();
  if (!t) { Grid.marks.clear(); Grid.draw(); header(); actions(); return; }
  if (Grid.lay.page) return;
  Drag.maybe(e, () => { if (!Grid.marks.has(t.p.id)) { Grid.marks.clear(); Grid.pick(t.p.id, true); } return picked(); });
});
Grid.scroller.addEventListener("click", e => {
  const t = Grid.at(...spot(e)); if (!t || Drag.justNow()) return;
  if (Grid.lay.page) { const c = t.covers ? t.covers[Math.min(t.covers.length - 1, Math.floor((spot(e)[0] - Grid.pad - t.x) / t.w * t.covers.length))] : t.p; Grid.zoom(1, spot(e), Grid.step === 1 ? 3 : 1, c.id); fit(); return; }
  const id = t.p.id;
  if (e.ctrlKey || e.metaKey) { Grid.marks.has(id) ? Grid.marks.delete(id) : Grid.marks.add(id); anchor = id; }
  else if (e.shiftKey) { const o = Grid.photos, a = o.findIndex(p => p.id === (anchor || Grid.cur)), b = o.indexOf(t.p); for (let i = Math.min(a, b); i <= Math.max(a, b); i++) Grid.marks.add(o[i].id); }
  else { Grid.marks.clear(); anchor = id; }
  Grid.pick(id, true); header(); actions();
});
Grid.scroller.addEventListener("dblclick", e => { const t = Grid.at(...spot(e)); if (t && !Grid.lay.page && !e.ctrlKey) openPhoto(t.p); });
Grid.scroller.addEventListener("pointermove", e => { const t = Grid.at(...spot(e)); Grid.hoverX = spot(e)[0]; if (t !== Grid.hover || (t && t.covers)) { Grid.hover = t; Grid.draw(); } Grid.scroller.style.cursor = t ? "pointer" : ""; });
Grid.scroller.addEventListener("pointerleave", () => { Grid.hover = null; Grid.draw(); });
app.addEventListener("contextmenu", e => {
  e.preventDefault(); const row = e.target.closest(".row"); if (row) return folderMenu(row.dataset.view, e.clientX, e.clientY);
  if (Viewer.open) return photoMenu(e.clientX, e.clientY);
  const t = e.target.closest("#scroll") && Grid.at(...spot(e)); if (t && !Grid.lay.page) { if (!Grid.marks.has(t.p.id)) Grid.marks.clear(); Grid.pick(t.p.id, true); photoMenu(e.clientX, e.clientY); }
});

// --- What the buttons and keys do ---
const under = e => { const r = (e && e.target.closest ? e.target.closest("button") : null) || $("actions"), b = r.getBoundingClientRect(); return e ? [b.left - 120, b.bottom + 8] : [innerWidth / 2 - 110, innerHeight / 3]; };
const ACT = {
  smaller() { Grid.zoom(-1); fit(); }, larger() { Grid.zoom(1); fit(); },
  level(e) { Grid.zoom(0, null, +e.target.dataset.to); fit(); },
  nav() { app.classList.toggle(app.classList.contains("drawer") ? "nav" : "nosidebar"); },
  hidden() { showHidden = !showHidden; sidebar(); },
  newfolder() { let n = 1, name = "New folder"; while (Lib.folders.some(f => f.name === name)) name = `New folder ${++n}`; Lib.folders.push({ name, hidden: false }); sidebar(); toast(`~/Pictures/${name} made`); },
  move(e) { moveMenu(...under(e)); }, delete() { trash(picked()); }, undo: takeBack,
  restore() { const p = Grid.marks.size ? picked() : Grid.photos; change(p, x => { x.deleted = undefined; }, `Restored ${many(p)} to where they were`); },
  empty() {
    const p = Grid.photos.slice();
    if (view === "Screenshots") return trash(p);
    ask("Empty Trash?", `${many(p)} will be deleted for good. This can’t be undone.`, "Empty", () => { p.forEach(x => Lib.photos.splice(Lib.photos.indexOf(x), 1)); undo = []; refresh(); });
  },
  back() { Viewer.close(); }, prev() { Viewer.go(-1); }, next() { Viewer.go(1); }, info() { Viewer.toggleInfo(); }, fit() { Viewer.zoomFit(); },
  copy() { toast("Copied"); }, files() { toast(`${picked()[0].name} shows in Files`); },
  gofolder() { const f = Viewer.p.folder; show(f || "timeline"); },
};
app.addEventListener("click", e => {
  const a = e.target.closest("[data-act]"), row = e.target.closest(".row"); if (a) { ACT[a.dataset.act](e); return; }
  if (row && !Drag.justNow()) show(row.dataset.view); else if (e.target.id === "veil") app.classList.remove("nav");
});
app.addEventListener("input", e => { if (e.target.id === "size") { Grid.zoom(0, null, +e.target.value); header(); Scrub.fit(); } });

addEventListener("keydown", e => {
  const k = e.key, cmd = e.ctrlKey || e.metaKey, take = f => { e.preventDefault(); f(); };
  if (["Shift", "Control", "Meta", "Alt"].includes(k)) return;
  if (ask.key) return take(() => ask.key(k)); if (menu.key) return take(() => menu.key(k));
  if (k === "?") return take(() => $("keys").classList.toggle("on")); if ($("keys").classList.contains("on")) return take(() => $("keys").classList.remove("on"));
  if (cmd && k.toLowerCase() === "z") return take(takeBack); if (cmd && k.toLowerCase() === "b") return take(ACT.nav);
  if (cmd && k.toLowerCase() === "c") return take(ACT.copy);
  const plus = k === "+" || k === "=", minus = k === "-" || k === "−";
  if (Viewer.open) {
    Viewer.wake();
    const V = { ArrowLeft: ACT.prev, k: ACT.prev, ArrowUp: ACT.prev, ArrowRight: ACT.next, j: ACT.next, l: ACT.next, ArrowDown: ACT.next, Escape: ACT.back, h: ACT.back, " ": ACT.back, Enter: ACT.back, i: ACT.info, d: ACT.delete, Delete: ACT.delete, Backspace: ACT.delete, m: () => ACT.move(), z: ACT.fit, 0: () => Viewer.zoomTo(1) };
    if (plus) return take(Viewer.zoomIn); if (minus) return take(Viewer.zoomOut); if (V[k] && (!cmd || k === "0")) take(V[k]); return;
  }
  Grid.keys = true; const page = Grid.lay && Grid.lay.page, row = Grid.size()[1] * .85;
  if (plus) return take(ACT.larger); if (minus) return take(ACT.smaller);
  if (cmd && k === "a") return take(() => { Grid.photos.forEach(p => Grid.marks.add(p.id)); Grid.draw(); header(); actions(); }); if (cmd) return;
  if (/^[1-9]$/.test(k)) { const id = shownRows()[k - 1]; if (id) take(() => show(id)); return; }
  const G = { ArrowLeft: () => Grid.move(-1, 0), h: () => Grid.move(-1, 0), ArrowRight: () => Grid.move(1, 0), l: () => Grid.move(1, 0), ArrowUp: () => Grid.move(0, -1), k: () => Grid.move(0, -1), ArrowDown: () => Grid.move(0, 1), j: () => Grid.move(0, 1),
    PageDown: () => Grid.scrollTo(Grid.scroller.scrollTop + row), PageUp: () => Grid.scrollTo(Grid.scroller.scrollTop - row), Home: () => Grid.pick(Grid.photos[0].id), End: () => Grid.pick(Grid.photos[Grid.photos.length - 1].id), g: () => Grid.pick(Grid.photos[0].id), G: () => Grid.pick(Grid.photos[Grid.photos.length - 1].id),
    Enter: enter, o: enter, " ": enter, d: ACT.delete, Delete: ACT.delete, Backspace: ACT.delete, m: () => ACT.move(), i: () => { if (!page) { enter(); Viewer.toggleInfo(true); } },
    s: () => { if (page) return; Grid.marks.has(Grid.cur) ? Grid.marks.delete(Grid.cur) : Grid.marks.add(Grid.cur); Grid.move(1, 0); header(); actions(); }, Escape: () => { Grid.marks.clear(); app.classList.remove("nav"); Grid.draw(); header(); actions(); } };
  function enter() { const p = Grid.photos.find(x => x.id === Grid.cur); if (!p) return; if (page) { Grid.zoom(1, null, Grid.step === 1 ? 3 : 1, p.id); fit(); } else openPhoto(p); }
  if (G[k] && Grid.photos.length) take(G[k]);
});

// --- The demo's switches, in the bottom bar: the choices to make, and the window's width ---
const CHOICES = [
  { id: "tiles", name: "Tiles", options: [["rows", "Own shape"], ["squares", "Squares"]], set: v => Grid.flowTo(() => { Grid.squares = v === "squares"; }) },
  { id: "zoom", name: "Zooming out", options: [["smooth", "Smaller and smaller"], ["levels", "Years · Months · Days"]], set: v => { const was = Grid.levels; Grid.levels = v === "levels"; if (was !== Grid.levels) { Grid.step = was ? Math.max(3, Grid.step + 1) : Math.max(2, Grid.step - 1); Grid.relayout(); } } },
  { id: "scrub", name: "Going back", options: [["waves", "Months as bars"], ["years", "Years"], ["thumb", "Only on scroll"]], set: v => { Scrub.kind = v; } },
  { id: "photo", name: "A photo opens", options: [["window", "Over the window"], ["pane", "Beside the sidebar"]], set: v => { Viewer.kind = v; app.dataset.photo = v; if (Viewer.open) Viewer.refresh(); } },
  { id: "width", name: "Width", options: [["full", "Full"], ["1400", "1400"], ["720", "720"], ["560", "560"], ["420", "420"]], set: v => { app.style.width = v === "full" ? "" : v + "px"; sized(); } },
];
const chosen = { tiles: "rows", zoom: "smooth", scrub: "waves", photo: "window", width: "full" };
function sized() {
  const w = app.clientWidth; app.classList.toggle("compact", w < 900); app.classList.toggle("drawer", w < 720); app.classList.toggle("phone", w < 520);
  if (w >= 720) app.classList.remove("nav"); Object.assign(Grid, { compact: w < 900, pad: w < 520 ? 14 : w < 900 ? 24 : 40 }); Grid.resize(); if (Grid.lay) { Grid.relayout(); fit(); }
}
function choose(id, v) { const c = CHOICES.find(x => x.id === id); if (!c || !c.options.some(o => o[0] === v)) return; chosen[id] = v; c.set(v); switches(); if (Grid.lay) fit(); }
function switches() {
  Desk.bottom.left.innerHTML = CHOICES.map(c => `<div class="choice"><span>${c.name}</span>${c.options.map(o => `<button class="${chosen[c.id] === o[0] ? "on" : ""}" data-c="${c.id}" data-v="${o[0]}">${o[1]}</button>`).join("")}</div>`).join("");
}
Desk.bottom.left.addEventListener("click", e => { const b = e.target.closest("[data-c]"); if (b) { choose(b.dataset.c, b.dataset.v); b.blur(); } });

Grid.onScroll = () => { Scrub.scrolled(); header(); };
sized(); switches();
CHOICES.forEach(c => { if (q.get(c.id)) choose(c.id, q.get(c.id)); });
show(q.get("view") || "timeline");
new ResizeObserver(sized).observe(app);
document.fonts.ready.then(() => Grid.draw());
