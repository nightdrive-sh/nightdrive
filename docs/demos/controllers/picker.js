// A control's action and the list to pick another from: the same in the pane at the side and in the card at the control.
// It lists only what that control can do (a knob turns, a pad is pressed, a stick moves), by group, with a search.
"use strict";
const Picker = {
  query: "", at: 0,
  open(d, c) { this.query = ""; this.at = Math.max(0, this.rows(c).findIndex(a => (a ? a.id : "") === (d.map[c.id] || ""))); },
  fits(a, c) { return a.for === c.for && (!a.pad || c.type === "pad"); },
  // null is "No action"
  rows(c) {
    const q = this.query.trim().toLowerCase(), all = ACTIONS.filter(a => this.fits(a, c));
    return q ? all.filter(a => `${a.name} ${a.group}`.toLowerCase().includes(q)) : [null, ...all];
  },
  html(d, c) {
    const a = Live.action(d, c);
    return `<div class="phead"><div class="t"><b>${esc(c.name)}</b><span>${esc(signal(d, c))}</span></div><button class="hb close" data-act="close" title="Close (Esc)">${Desk.icon("x", 17)}</button></div>
      <div class="nowrow">${Desk.icon(a ? a.icon : "circle-slash", 18)}<div class="t"><b>${esc(a ? a.name : "No action")}</b><span>${esc(a ? a.group : "Rules can still use its signal")}</span></div><strong></strong></div>
      ${a && a.level ? '<div class="meter"><i></i></div>' : ""}${a && a.about ? `<p class="about">${esc(a.about)}</p>` + this.legend() : ""}
      <label class="field">${Desk.icon("search", 16)}<input placeholder="Search actions" value="${esc(this.query)}" spellcheck="false"></label>
      <div class="list">${this.list(d, c)}</div>`;
  },
  legend() { return `<div class="legend">${Object.values(STATES).map(([color, name]) => `<span><i style="background:${color}"></i>${name}</span>`).join("")}</div>`; },
  list(d, c) {
    let group = ""; const rows = this.rows(c); this.at = Math.min(this.at, Math.max(0, rows.length - 1));
    return rows.map((a, i) => {
      const head = a && a.group !== group ? `<h4>${esc(group = a.group)}</h4>` : "", id = a ? a.id : "", is = (d.map[c.id] || "") === id;
      const dot = a && a.for === "press" && (a.lamp || a.scene) ? `<i class="dot" style="background:${a.lamp ? LIGHTS[a.lamp].color : SCENES[a.scene]}"></i>` : "";
      return `${head}<div class="opt${i === this.at ? " cur" : ""}${is ? " is" : ""}" data-pick="${id}">${Desk.icon(a ? a.icon : "circle-slash", 16)}<span>${esc(a ? a.name : "No action")}</span>${dot}<small data-now="${id}"></small>${is ? Desk.icon("check", 15) : ""}</div>`;
    }).join("") || `<p class="about">Nothing a ${c.type === "btn" || c.type === "round" ? "button" : c.type} can do matches.</p>`;
  },
  // What changes by itself: the values
  paint(root, d, c) {
    const a = Live.action(d, c), v = root.querySelector(".nowrow strong"), m = root.querySelector(".meter i");
    const run = a && a.id === "claude" ? Live.run(d, c) : null;
    if (v) { v.textContent = run ? STATES[run.state][1] : a && a.id !== "claude" ? Live.now(a) : ""; v.style.color = run ? STATES[run.state][0] : ""; }
    if (run) root.querySelector(".nowrow .t span").textContent = run.name;
    if (m) m.style.width = LEVELS[a.level] + "%";
    root.querySelectorAll("[data-now]").forEach(e => { const x = ACTION[e.dataset.now]; e.textContent = x ? Live.now(x) : ""; });
  },
};
