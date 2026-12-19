// The bottom bar demo (#5503): draws data.js' desk in the bottom bar the way Jari picked (index.html's comment), and
// plays its events. Each thing in the bar is an item with a key; a render works out the items and their order, and
// sync() turns the bar into that, so an item that comes slides in, one that goes folds away, and one that changes glows.
"use strict";
(() => {
  const left = Desk.bottom.left, right = Desk.bottom.right;
  const I = (name, size) => Desk.icon(name, size);
  // The top bar keeps what lasts: the Claude menu's robot goes, its sessions are down here (#5501)
  [...Desk.top.mods.children].find(p => p.innerHTML.includes('d="M12 8V4H8"'))?.remove();

  const params = new URLSearchParams(location.search);
  let s = startState(), step = 0, auto = null;

  // --- Items: { key, cls, html } ---
  const ICON = { working: "loader", asking: "message-circle-question", permission: "shield-alert", done: "circle-check-big",
                 waiting: "chevron-right" };
  const ago = m => !m ? "" : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
  const urgent = x => x.state === "asking" || x.state === "permission";
  // A session's chip: its state's icon, its name and how long it has worked or waited (none for a lead or a done one)
  function sessionItem(x) {
    const st = x.lead && !urgent(x) ? "lead" : x.state;
    const stuck = x.mins >= 30 && x.state !== "done";
    const t = !x.lead && x.state !== "done" ? ago(x.mins) : "";
    return { key: x.id, cls: `item session s-${st}${stuck ? " stuck" : ""}`,
             html: I(st === "lead" ? "bot" : ICON[x.state]) + `<span class="name">${x.name}</span>` + (t ? `<span class="t">${t}</span>` : "") };
  }
  // The right end, from the left: each quick task's icon, Forge (how far, no time), the paper print, the music, Ask Claude
  function rightItems() {
    // A quick task is its icon alone, as in the bar now (SessionsQuickIcon.qml); its line is the tooltip
    const out = s.quick.map(q => ({ key: q.id, cls: "item quick", html: `<span title="${q.text}">${I(q.icon)}</span>` }));
    const f = s.forge, p = s.paper, m = s.music;
    if (f) out.push({ key: "forge", cls: `item forge${f.done ? " done" : ""}`, html: f.done
      ? `${I("circle-check-big")}<span>Printed</span>`
      : `${I("box")}<span>${f.pct} %</span>` });
    if (p) out.push({ key: "paper", cls: "item paper", html: `${I("printer")}<span>Page ${p.page}/${p.pages}</span>` });
    if (m) out.push({ key: "music", cls: `item music${m.playing ? " playing" : ""}`,
      html: `${I("music")}<span class="name">${m.song}</span><span class="t">${m.artist}</span>`
          + `<span class="btn" data-act="play">${I(m.playing ? "pause" : "play")}</span>` });
    out.push({ key: "ask", cls: "item ask", html: `${I("bot")}<span>Ask Claude</span>` });
    return out;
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
      e.style.maxWidth = "none"; e.style.width = e.offsetWidth + "px"; void e.offsetWidth;
      e.classList.add("leaving"); e.style.width = "0px";
      setTimeout(() => { e.remove(); share(); }, 340);
    }
  }

  // --- The sessions share the room left of the rest, never folded or bundled: each is as wide as its name and time;
  // crowded, the times go first (SessionsBar's order), then the widest are cut to an equal share of what the narrower
  // leave, the name shortened and the icon whole ---
  function share() {
    const chips = [...left.children].filter(e => !e.classList.contains("leaving"));
    chips.forEach(e => { e.style.maxWidth = ""; e.classList.remove("notime"); });
    const gap = 2, room = left.clientWidth - gap * Math.max(0, chips.length - 1)
                        - [...left.children].filter(e => e.classList.contains("leaving")).reduce((a, e) => a + e.offsetWidth + gap, 0);
    const sum = () => chips.reduce((a, e) => a + e.scrollWidth, 0);
    if (sum() <= room) return;
    chips.forEach(e => e.classList.add("notime"));
    const wants = chips.map(e => e.scrollWidth);
    if (sum() <= room) return;
    let rest = room, n = chips.length, cap = rest / n;
    // Water-filling: the chips under the share keep their width and leave their unused share to the others
    for (const w of [...wants].sort((a, b) => a - b)) {
      if (w > cap) break;
      rest -= w; n -= 1; cap = n ? rest / n : cap;
    }
    chips.forEach((e, i) => { if (wants[i] > cap) e.style.maxWidth = Math.floor(cap) + "px"; });
  }

  function render(animate) {
    sync(right, rightItems(), animate);
    sync(left, s.sessions.map(sessionItem), animate);
    share();
  }

  // The music's button works: play and pause
  Desk.bottom.el.addEventListener("click", e => {
    if (e.target.closest(".btn") && s.music) { s.music.playing = !s.music.playing; render(true); }
  });

  // --- Events: E the next, A by itself, R from the start ---
  const what = document.getElementById("what");
  function next(animate = true) {
    if (step >= EVENTS.length) { s = startState(); step = 0; what.textContent = "Back to the start"; render(animate); return; }
    const [label, change] = EVENTS[step++];
    change(s); what.textContent = `${step}/${EVENTS.length} ${label}`;
    render(animate);
  }
  function reset() { s = startState(); step = 0; what.textContent = ""; left.replaceChildren(); right.replaceChildren(); render(false); }
  document.addEventListener("keydown", e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key.toLowerCase();
    if (k === "e") next();
    else if (k === "a") { if (auto) { clearInterval(auto); auto = null; } else { next(); auto = setInterval(next, 2200); } }
    else if (k === "r") reset();
  });
  addEventListener("resize", share);

  reset();
  for (let i = +(params.get("step") || 0); i > 0; i--) next(false);
})();
