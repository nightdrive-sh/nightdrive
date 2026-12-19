// The bottom bar demo (#5503): draws data.js' desk in the bottom bar one of three ways (index.html's comment), and
// plays its events. Each thing in the bar is an item with a key; a render works out the items and their order, and
// sync() turns the bar into that, so an item that comes slides in, one that goes folds away, and one that changes glows.
"use strict";
(() => {
  const bar = Desk.bottom.el, left = Desk.bottom.left, right = Desk.bottom.right, card = document.getElementById("card");
  const I = (name, size) => Desk.icon(name, size);
  // The top bar keeps what lasts: the Claude menu's robot goes, its sessions are down here (#5501)
  [...Desk.top.mods.children].find(p => p.innerHTML.includes('d="M12 8V4H8"'))?.remove();

  const params = new URLSearchParams(location.search);
  let mode = params.get("mode") || (() => { try { return localStorage.getItem("bottomBarDemoMode"); } catch (e) { return null; } })() || "1";
  let s = startState(), step = 0, auto = null;

  // --- Items: { key, cls, html } ---
  const ICON = { working: "loader", asking: "message-circle-question", permission: "shield-alert", done: "circle-check-big",
                 waiting: "chevron-right" };
  const ago = m => !m ? "" : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
  const urgent = x => x.state === "asking" || x.state === "permission";
  // A session's chip at a level: full (name and time), name (no time), short (the name cut short), icon (its state's
  // icon alone)
  function sessionItem(x, level) {
    const st = x.lead && !urgent(x) ? "lead" : x.state;
    const stuck = x.mins >= 30 && x.state !== "done";
    const t = level === "full" && !x.lead && x.state !== "done" ? ago(x.mins) : "";
    const html = I(st === "lead" ? "bot" : ICON[x.state])
               + (level === "icon" ? "" : `<span class="name">${x.name}</span>` + (t ? `<span class="t">${t}</span>` : ""));
    return { key: x.id, cls: `item s-${st}${stuck ? " stuck" : ""}${level === "icon" ? " dot lists" : level === "short" ? " short" : ""}`, html };
  }
  // "Claude ×N": every session in one chip, the ones that want you as icons after it
  function foldItem() {
    const want = s.sessions.filter(urgent).map(x => `<span class="s-${x.state}">${I(ICON[x.state])}</span>`).join("");
    return { key: "fold", cls: "item fold s-lead lists",
             html: `${I("bot")}<span class="name">Claude ×${s.sessions.length}</span>${want ? `<span class="urgent">${want}</span>` : ""}` };
  }
  const line = frac => `<span class="bar"><i style="width:${Math.round(frac * 100)}%"></i></span>`;
  // The rest, in the order they stand: Forge, paper, music, quick tasks (beside Ask Claude, as now). rich: 3 Dots gives
  // them the room the sessions leave, so they say more and show how far they are
  function rest(rich) {
    const out = [], f = s.forge, p = s.paper, m = s.music, q = s.quick;
    if (f) out.push({ key: "forge", cls: `item forge${f.done ? " done" : ""}`, html: f.done
      ? `${I(f.done ? "circle-check-big" : "box")}<span>Printed</span>${rich ? `<span class="t">${f.file}</span>` : ""}`
      : `${I("box")}<span>${f.pct} %</span><span class="t">${f.left}${rich ? " · " + f.file : ""}</span>${rich ? line(f.pct / 100) : ""}` });
    if (p) out.push({ key: "paper", cls: "item paper",
      html: `${I("printer")}<span>Page ${p.page}/${p.pages}</span>${rich ? `<span class="t">${p.file}</span>${line(p.page / p.pages)}` : ""}` });
    if (m) out.push({ key: "music", cls: `item music${m.playing ? " playing" : ""}`,
      html: `${I("music")}<span class="name">${m.song}</span><span class="t">${m.artist}</span>`
          + `<span class="btn" data-act="play">${I(m.playing ? "pause" : "play")}</span>`
          + (rich ? `<span class="btn" data-act="next">${I("skip-forward")}</span>${line(m.at / 100)}` : "") });
    if (q) out.push({ key: "quick", cls: "item quick", html: `${I("list-checks")}<span>${q.done}/${q.total}</span>${rich ? '<span class="t">quick tasks</span>' : ""}` });
    return out;
  }
  const ask = { key: "ask", cls: "item ask", html: `${I("bot")}<span>Ask Claude</span>` };
  const sep = { key: "sep", cls: "sep", html: "" };

  // --- Measuring: an item list's width, laid out out of sight as the bar would ---
  const meter = document.createElement("div");
  meter.style.cssText = "position:absolute;visibility:hidden;display:flex;gap:2px;white-space:nowrap;left:0;top:0";
  bar.append(meter);
  function width(items) {
    meter.innerHTML = items.map(i => `<div class="${i.cls}">${i.html}</div>`).join("");
    return meter.scrollWidth;
  }

  // --- The layout of each way: the left end's items and the right end's ---
  function layout() {
    const room = bar.clientWidth - 12 - 6;   // the bar's padding and the gap between its ends
    if (mode === "3") return [s.sessions.map(x => sessionItem(x, "icon")), [...rest(true), ask]];
    if (mode === "2") {
      const r = [...rest(false), ask], free = room - width(r);
      const level = ["full", "name", "short", "icon"].find(l => width(s.sessions.map(x => sessionItem(x, l))) <= free) || "icon";
      return [s.sessions.map(x => sessionItem(x, level)), r];
    }
    // 1 Row: the sessions, a dot, the rest; the sessions fold when they don't fit whole, then the times go first
    const after = s.sessions.length ? [sep, ...rest(false)] : rest(false), free = room - width([ask]);
    for (const level of ["full", "name"]) {
      const l = [...s.sessions.map(x => sessionItem(x, level)), ...after];
      if (width(l) <= free) return [l, [ask]];
    }
    return [[...(s.sessions.length ? [foldItem()] : []), ...after], [ask]];
  }

  // --- sync: the container's children become the items, moving and animating only what changed ---
  function sync(box, items, animate) {
    const have = new Map([...box.children].filter(e => !e.classList.contains("leaving")).map(e => [e.dataset.key, e]));
    let prev = null;
    for (const it of items) {
      let e = have.get(it.key);
      if (e) {
        have.delete(it.key);
        const keep = ["entering", "changed"].filter(c => e.classList.contains(c));
        if (e.dataset.html !== it.html && animate) { e.classList.remove("changed"); void e.offsetWidth; keep.push("changed"); }
        e.className = [it.cls, ...keep].join(" ");
        if (e.dataset.html !== it.html) { e.innerHTML = it.html; e.dataset.html = it.html; }
      } else {
        e = document.createElement("div");
        e.dataset.key = it.key; e.className = it.cls; e.innerHTML = it.html; e.dataset.html = it.html;
        if (animate) e.classList.add("entering");
      }
      e.onanimationend = ev => { if (ev.target === e) e.classList.remove("entering", "changed"); };
      const next = prev ? prev.nextSibling : box.firstChild;
      if (next !== e) box.insertBefore(e, next);
      prev = e;
    }
    for (const e of have.values()) {
      if (!animate) { e.remove(); continue; }
      e.style.width = e.offsetWidth + "px"; void e.offsetWidth;
      e.classList.add("leaving"); e.style.width = "0px";
      setTimeout(() => e.remove(), 340);
    }
  }

  function render(animate) {
    const [l, r] = layout();
    sync(left, l, animate); sync(right, r, animate);
    if (card.classList.contains("open")) fillCard();
  }

  // --- The sessions listed above the folded chip or the dots, while the mouse is on them or the list ---
  let anchor = null, closing = null;
  function fillCard() {
    if (!s.sessions.length) return closeCard();
    card.innerHTML = s.sessions.map(x => { const i = sessionItem(x, "full");
      return `<div class="${i.cls}${anchor && anchor.dataset.key === x.id ? " hot" : ""}">${i.html}</div>`; }).join("");
  }
  function openCard(el) {
    clearTimeout(closing); anchor = el; fillCard();
    const r = el.getBoundingClientRect();
    card.style.left = Math.max(6, Math.min(r.left - 6, innerWidth - card.offsetWidth - 6)) + "px";
    card.classList.add("open");
  }
  function closeCard() { anchor = null; card.classList.remove("open"); }
  bar.addEventListener("mouseover", e => { const el = e.target.closest(".lists"); if (el && el !== anchor) openCard(el); });
  const later = e => { if (!e.relatedTarget?.closest?.(".lists, #card")) closing = setTimeout(closeCard, 180); };
  bar.addEventListener("mouseout", later);
  card.addEventListener("mouseout", later);
  card.addEventListener("mouseover", () => clearTimeout(closing));

  // The music's buttons work: play and pause, the next song
  bar.addEventListener("click", e => {
    const b = e.target.closest(".btn"); if (!b || !s.music) return;
    if (b.dataset.act === "play") s.music.playing = !s.music.playing;
    else { const i = (SONGS.findIndex(x => x[0] === s.music.song) + 1) % SONGS.length;
           Object.assign(s.music, { song: SONGS[i][0], artist: SONGS[i][1], at: 0, playing: true }); }
    render(true);
  });
  setInterval(() => { if (s.music?.playing && s.music.at < 100) { s.music.at += 1; if (mode === "3") render(true); } }, 2000);

  // --- Events: E the next, A by itself, R from the start ---
  const what = document.getElementById("what");
  function next(animate = true) {
    if (step >= EVENTS.length) { s = startState(); step = 0; what.textContent = "Back to the start"; render(animate); return; }
    const [label, change] = EVENTS[step++];
    change(s); what.textContent = `${step}/${EVENTS.length} ${label}`;
    render(animate);
  }
  function setMode(m) {
    mode = m; left.replaceChildren(); right.replaceChildren(); closeCard(); render(false);
    document.querySelectorAll("#demo button").forEach(b => b.classList.toggle("on", b.dataset.m === m));
    try { localStorage.setItem("bottomBarDemoMode", m); } catch (e) {}
  }
  document.querySelectorAll("#demo button").forEach(b => b.onclick = () => setMode(b.dataset.m));
  document.addEventListener("keydown", e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key.toLowerCase();
    if ("123".includes(k) && k.length === 1) setMode(k);
    else if (k === "e") next();
    else if (k === "a") { if (auto) { clearInterval(auto); auto = null; } else { next(); auto = setInterval(next, 2200); } }
    else if (k === "r") { s = startState(); step = 0; what.textContent = ""; setMode(mode); }
  });
  addEventListener("resize", () => render(false));

  setMode(mode);
  for (let i = +(params.get("step") || 0); i > 0; i--) next(false);
  // card=1 opens the list at once, without its fade (a shot is taken before a transition ends)
  if (params.get("card")) { const el = bar.querySelector(".lists"); card.style.transition = "none"; if (el) openCard(el); }
})();
