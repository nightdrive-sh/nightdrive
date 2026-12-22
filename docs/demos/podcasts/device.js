// One device showing the app: the computer's window or the phone. Each has its own page, way back, menu and sheet over the
// one Store. It redraws whole when something changes and moves only the times and lines each second (tick).
"use strict";
class Device {
  constructor(root, id) {
    Object.assign(this, { root, id, phone: id === "phone", page: { name: "news" }, back: [], query: "", cur: null, open: false });
    root.innerHTML = `<div class="side"></div><div class="main"><div class="head"></div><div class="page"></div><div class="bar"></div><div class="tabs"></div></div><div class="pane"></div><div class="full"></div><div class="veil" data-act="shut"></div><div class="menu"></div><div class="toast"></div>`;
    this.el = Object.fromEntries(["side", "head", "page", "bar", "tabs", "pane", "full", "menu", "toast"].map(c => [c, root.querySelector("." + c)]));
    root.addEventListener("click", e => { const a = e.target.closest("[data-act]"); if (a && !this.dragged) this.act(a.dataset.act, a.dataset, a); });
    root.addEventListener("input", e => { if (e.target.id === "q") { this.query = e.target.value; this.draw(); } });
    root.addEventListener("pointerdown", e => this.press(e));
    Store.onChange(() => this.draw()); Store.onTick(() => this.tick());
    new ResizeObserver(() => this.size()).observe(root); this.size();
  }
  // The size classes: by width alone, the same on the computer and the phone; `touch` is the finger's
  size() {
    const w = this.root.clientWidth, on = (c, v) => this.root.classList.toggle(c, v); if (!w) return;
    on("compact", w < 900); on("drawer", w < 720); on("phone", w < 520); on("touch", this.phone); on("wide", w >= 1000);
    this.phoneSize = w < 520; this.draw();
  }

  // --- Drawing ---
  rows() {
    return [["news", "podcast", "New episodes", Store.news().length], ["queue", "list-music", "Up Next", S.queue.length], ...(this.phone ? [["pods", "layout-grid", "Podcasts", ""]] : []),
            ["search", "search", "Search", ""], ...(Picks.claude === "page" ? [["claude", "sparkles", "For you", ""]] : [])];
  }
  draw() {
    const { el, root, page } = this, d = this, f = document.activeElement, typing = root.contains(f) && f.id, caret = typing && f.selectionStart;
    const v = Pages[page.name](this, page), tabs = this.phone && Picks.nav === "tabs", top = el.page.scrollTop;
    root.classList.toggle("withpane", Picks.player === "pane" && root.classList.contains("wide")); root.classList.toggle("withtabs", tabs); root.classList.toggle("opened", this.open && !!S.playing);
    const row = ([id, ic, name, n], cls = "") => `<div class="row${page.name === id ? " on" : ""}${cls}" data-act="go" data-page="${id}">${icon(ic, 17)}<span>${name}</span><b>${n || ""}</b></div>`;
    el.side.innerHTML = `<div class="logo">Podcasts</div><div class="rows">${this.rows().map(r => row(r)).join("")}<div class="sec">Podcasts</div>${PODS.filter(p => p.sub).map(p => `<div class="row podrow${page.pod === p.id ? " on" : ""}" data-act="podcast" data-pod="${p.id}">${Covers.img(p)}<span>${esc(p.name)}</span><b>${Store.news().filter(e => e.pod === p).length || ""}</b></div>`).join("")}</div>`;
    const menu = this.phone && !tabs && !v.deep;            // Companion's: the name is the button to the other pages
    el.head.innerHTML = (v.deep || this.phone ? hb("goback", "chevron-left", v.deep ? "Back  Esc" : "Nightdrive", "", 20) : hb("nav", "panel-left", "Sidebar  ⌘B").replace('"hb"', '"hb navbtn"'))
      + `<div class="names"${menu ? ' data-act="nav"' : ""}><div class="title">${v.bare ? "" : esc(v.title)}${menu ? icon("chevron-down", 17) : ""}</div>${v.sub ? `<div class="sub">${v.sub}</div>` : ""}</div>`
      + (this.phone && !S.net ? `<span class="net" title="No network">${icon("wifi-off", 17)}</span>` : "");
    el.head.classList.toggle("deep", !!v.deep);
    el.page.innerHTML = `<div class="col">${v.body}</div>`;
    el.bar.innerHTML = root.classList.contains("withpane") ? "" : Player.bar(d); el.pane.innerHTML = root.classList.contains("withpane") ? Player.pane(d) : ""; el.full.innerHTML = Player.now(d);
    el.tabs.innerHTML = tabs ? this.rows().map(([id, ic, name]) => `<button class="${(this.back[0] || page).name === id ? "on" : ""}" data-act="go" data-page="${id}">${icon(ic, 21)}<span>${name.replace("New episodes", "New")}</span></button>`).join("") : "";
    el.page.scrollTop = this.moved ? 0 : top; this.moved = false;
    if (typing) { const n = root.querySelector("#" + typing); if (n) { n.focus({ preventScroll: true }); n.setSelectionRange(caret, caret); } }
  }
  tick() {
    const all = (k, f) => this.root.querySelectorAll(`[data-${k}]`).forEach(x => f(x, EP[x.dataset[k]]));
    all("line", (x, e) => { if (!this.seeking) x.style.width = (S.place[e.id] || 0) / e.secs * 100 + "%"; });
    all("at", (x, e) => { x.textContent = clock(S.place[e.id] || 0); }); all("to", (x, e) => { x.textContent = "−" + clock(Store.left(e)); });
    all("left", (x, e) => { x.textContent = S.place[e.id] ? mins(Store.left(e)) + " left" : mins(e.secs); });
    all("ring", (x, e) => { x.querySelector(".v").setAttribute("stroke-dasharray", `${(S.files[e.id] || 0) * 100} 100`); }); all("pct", (x, e) => { x.textContent = Math.round((S.files[e.id] || 0) * 100) + " %"; });
  }

  // --- Going about ---
  show(page, deep) { if (deep) this.back.push(this.page); else this.back = []; Object.assign(this, { page, open: false, cur: null, moved: true }); this.shut(); this.draw(); }
  shut() { this.root.classList.remove("nav"); this.el.menu.className = "menu"; this.root.classList.remove("sheet"); }
  goback() { if (this.open) { this.open = false; this.draw(); } else if (this.back.length) { this.page = this.back.pop(); this.moved = true; this.draw(); } }
  say(text, undo) { const t = this.el.toast; t.innerHTML = `<span>${esc(text)}</span>${undo ? `<button data-act="undo">Undo</button>` : ""}`; t.classList.add("on"); clearTimeout(this.saying); this.saying = setTimeout(() => t.classList.remove("on"), 4200); }
  act(name, { ep, pod, page, words } = {}, from) {
    const e = EP[ep], p = POD[pod], noNet = () => this.say("Not downloaded, and there is no network"), skip = n => S.playing && Store.seek((S.place[S.playing] || 0) + n);
    const A = {
      go: () => this.show({ name: page }), podcast: () => this.show({ name: "podcast", pod }, true), episode: () => this.show({ name: "episode", ep }, true), queuepage: () => this.show({ name: "queue" }),
      goback: () => this.back.length ? this.goback() : this.say("Companion’s home"), close: () => this.goback(), open: () => { this.open = true; this.draw(); }, shut: () => this.shut(),
      nav: () => this.root.classList.toggle(this.phone || this.root.classList.contains("drawer") ? "nav" : "nosidebar"),
      toggle: () => Store.toggle(this.id) || noNet(), play: () => (S.playing === ep ? Store.toggle(this.id) : Store.play(e, this.id)) || noNet(),
      back15: () => skip(-BACK), on30: () => skip(ON),
      enqueue: () => { if (S.playing === ep) { this.shut(); return this.say("It is the one playing"); } Store.enqueue(ep); this.shut(); this.say("Added to Up Next", true); }, first: () => { if (S.playing === ep) { this.shut(); return this.say("It is the one playing"); } Store.enqueue(ep, true); this.shut(); this.say("Plays next", true); },
      unqueue: () => { Store.unqueue(ep); this.shut(); this.say("Removed from Up Next", true); }, mark: () => { const was = S.played.has(ep); Store.mark(ep); this.shut(); this.say(was ? "Marked as not played" : "Marked as played", true); },
      download: () => { Store.download(ep); this.shut(); }, subscribe: () => { Store.subscribe(p); this.say(p.sub ? `Subscribed to ${p.name}` : `Unsubscribed from ${p.name}`, true); },
      undo: () => { Store.takeBack(); this.el.toast.classList.remove("on"); }, more: () => this.menu(e, from),
      topic: () => { this.query = words; this.draw(); }, interest: () => Claude.ask(words), askclaude: () => Claude.ask(this.query.trim()),
    };
    A[name]();
  }
  // An episode's menu: at its button, or a sheet from the foot of a phone
  menu(e, from) {
    const m = this.el.menu, it = (act, ic, text, key = "") => `<div class="mi" data-act="${act}" data-ep="${e.id}" data-pod="${e.pod.id}">${icon(ic, 17)}<span>${text}</span><b>${this.phone ? "" : key}</b></div>`, q = S.queue.includes(e.id), f = S.files[e.id];
    m.innerHTML = it("first", "skip-forward", "Play next", "⇧Q") + it(q ? "unqueue" : "enqueue", q ? "x" : "list-plus", q ? "Remove from Up Next" : "Add to Up Next", "Q") + it("mark", "check", S.played.has(e.id) ? "Mark as not played" : "Mark as played", "E")
      + (this.phone ? it("download", f == null ? "arrow-down-to-line" : "trash-2", f == null ? "Download" : f === 1 ? "Remove the download" : "Stop downloading") : "") + `<hr>` + it("podcast", "podcast", esc(e.pod.name));
    m.classList.add("on"); this.root.classList.add("sheet");
    if (this.phoneSize || !from) { m.style.cssText = ""; return; }
    const b = from.getBoundingClientRect(), r = this.root.getBoundingClientRect(); m.style.cssText = `right:${Math.max(8, r.right - b.right)}px;top:${Math.min(b.bottom - r.top + 4, r.height - m.offsetHeight - 12)}px`;
  }

  // --- Dragging: the place on the track, and a row of Up Next by its grip ---
  press(e) {
    const track = e.target.closest("[data-seek]"), grip = e.target.closest(".grip"); this.dragged = false;
    const follow = (move, up) => { const end = () => { removeEventListener("pointermove", move); removeEventListener("pointerup", end); removeEventListener("pointercancel", end); up(); setTimeout(() => { this.dragged = false; }); }; addEventListener("pointermove", move); addEventListener("pointerup", end); addEventListener("pointercancel", end); };
    if (track) {
      const box = track.getBoundingClientRect(), ep = EP[S.playing]; let part = 0; e.preventDefault(); this.seeking = true;
      const move = m => { part = Math.max(0, Math.min(1, (m.clientX - box.left) / box.width)); track.firstElementChild.style.width = part * 100 + "%"; track.previousElementSibling.textContent = clock(part * ep.secs); };
      move(e); follow(move, () => { this.seeking = false; if (S.playing === ep.id) Store.seek(part * ep.secs); });
    } else if (grip) {
      const row = grip.closest(".ep"), list = row.parentElement; e.preventDefault(); row.classList.add("lifted");
      follow(m => { this.dragged = true; const over = [...list.children].find(x => { const b = x.getBoundingClientRect(); return x !== row && m.clientY > b.top && m.clientY < b.bottom; }); if (!over) return;
        const b = over.getBoundingClientRect(), down = row.compareDocumentPosition(over) & Node.DOCUMENT_POSITION_FOLLOWING;
        if (down ? m.clientY > b.top + b.height / 2 : m.clientY < b.top + b.height / 2) down ? over.after(row) : over.before(row); },
      () => { row.classList.remove("lifted"); if (list.isConnected) Store.order([...list.children].map(x => x.dataset.ep)); });
    }
  }

  // --- The computer's keys ---
  key(e) {
    const k = e.key, cmd = e.ctrlKey || e.metaKey, typing = e.target.tagName === "INPUT", take = f => { e.preventDefault(); f(); };
    if (typing) { if (k === "Escape") take(() => e.target.blur()); else if (k === "Enter" && e.target.value.trim()) take(() => { if (e.target.id === "say" || Picks.claude === "search") Claude.ask(e.target.value.trim()); }); return; }
    if (cmd) { if (k === "b") take(() => this.act("nav")); if (k === "z") take(() => this.act("undo")); return; }
    if (e.target.tagName === "BUTTON" && k === "Enter") return;
    const eps = [...this.el.page.querySelectorAll(".ep")].map(x => x.dataset.ep), at = eps.indexOf(this.cur), ep = this.cur;
    const move = n => { if (!eps.length) return; this.cur = eps[Math.max(0, Math.min(eps.length - 1, at < 0 ? 0 : at + n))]; this.draw(); this.el.page.querySelector(".cur").scrollIntoView({ block: "nearest" }); };
    const shift = n => { const q = S.queue.slice(), i = q.indexOf(ep), j = i + n; if (this.page.name !== "queue" || i < 0 || j < 0 || j >= q.length) return; [q[i], q[j]] = [q[j], q[i]]; Store.order(q); };
    const K = { " ": () => this.act("toggle"), ArrowLeft: () => this.act("back15"), ArrowRight: () => this.act("on30"), j: () => move(1), ArrowDown: () => move(1), k: () => move(-1), ArrowUp: () => move(-1), J: () => shift(1), K: () => shift(-1),
      Escape: () => { if (this.el.menu.classList.contains("on") || this.root.classList.contains("nav")) this.shut(); else this.goback(); }, h: () => this.goback(), n: () => { this.open = !this.open; this.draw(); },
      "/": () => { this.show({ name: "search" }); this.root.querySelector("#q")?.focus(); } };
    if (ep) Object.assign(K, { Enter: () => this.act("episode", { ep }), l: () => this.act("episode", { ep }), p: () => this.act("play", { ep }), q: () => this.act(S.queue.includes(ep) ? "unqueue" : "enqueue", { ep }), Q: () => this.act("first", { ep }), e: () => this.act("mark", { ep }),
      m: () => this.act("more", { ep }, this.el.page.querySelector(".cur [data-act=more]")), d: () => S.queue.includes(ep) && this.act("unqueue", { ep }) });
    if (/^[1-9]$/.test(k)) { const r = this.rows()[k - 1]; if (r) take(() => this.show({ name: r[0] })); } else if (K[k]) take(K[k]);
  }
}
