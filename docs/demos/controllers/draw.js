// A device drawn: its body, its controls where data.js puts them, and each one's action on it (a Launchkey's under or on
// the control, an Xbox controller's beside the body with a line to it). build() makes it, paint() keeps it live.
"use strict";
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
// Units of a 1000 wide drawing in the drawing's own width, so all of it scales as one
const u = n => `calc(${n} * var(--u))`;
const at = (x, y, w, h) => `left:${u(x)};top:${u(y)};width:${u(w)};height:${u(h)}`;
const shortName = a => a ? a.short || a.name : "";

const Draw = {
  build(d, picked) {
    return `<div class="device ${d.id}" style="--ratio:${d.w}/${d.h}">${d === XBOX ? this.xboxBody(picked) : this.keysBody()}${d.controls.map(c => this.control(d, c)).join("")}</div>`;
  },
  // Its light is there from the start: set after, every redraw would fade the pads in again
  control(d, c) {
    const a = Live.action(d, c), l = Live.light(d, c), printed = c.print ? (/^[a-z][a-z0-9-]+$/.test(c.print) ? Desk.icon(c.print) : `<i>${c.print}</i>`) : "";
    const inner = { knob: '<svg viewBox="0 0 48 48"><path class="ring"/><path class="val"/></svg><b class="cap"><u></u></b>', wheel: '<b class="grip"></b>', stick: '<b class="hat"></b>', pad: "" }[c.type] ?? printed;
    const label = c.type === "pad" ? `<span class="lab"></span>` : "";
    return `<button class="c ${c.type}${c.guide ? " guide" : ""}${c.tight ? " tight" : ""}" data-c="${c.id}" style="${at(c.x, c.y, c.w, c.h)}${c.tint ? ";--tint:" + c.tint : ""}${l ? ";--light:" + l.color : ""}" data-light="${l ? l.how : ""}" title="${esc(c.name)}: ${esc(a ? a.name : "no action")}">${inner}${label}</button>`
      + (d === LAUNCHKEY ? (c.type === "pad" || c.tight ? "" : `<span class="under" data-l="${c.id}" style="left:${u(c.x + c.w / 2)};top:${u(c.y + c.h + 3)};--room:${u(c.type === "knob" ? 74 : c.w + 6)}"></span>`)
        : `<button class="beside ${c.side}" data-l="${c.id}" data-c="${c.id}" style="top:${u(c.ly)}"></button>`);
  },
  keysBody() {
    const white = 800 / 15, blacks = [0, 1, 3, 4, 5, 7, 8, 10, 11, 12];
    return `<div class="body"></div><div class="lcd" style="${at(28, 34, 134, 46)}"><b></b><span></span></div>`
      + ["Shift", "Settings"].map((t, i) => `<span class="own" style="${at(28 + i * 70, 92, 64, 22)}">${t}</span>`).join("")
      + ["Octave −", "Octave +"].map((t, i) => `<span class="own" style="${at(28, 134 + i * 34, 78, 26)}">${t}</span>`).join("")
      + `<div class="keys" style="${at(172, 292, 800, 226)}">${Array.from({ length: 15 }, () => "<i></i>").join("")}${blacks.map(n => `<u style="left:${u((n + 1) * white - 15)}"></u>`).join("")}</div>`;
  },
  // The controller's outline, and a line from each label to its control
  xboxBody(picked) {
    const half = "M500 118 C440 118 420 106 372 108 C310 110 276 142 258 198 C236 270 214 372 212 446 C211 506 238 530 270 522 C312 511 338 452 372 426 C392 411 420 408 500 408";
    const lines = XBOX.controls.map(c => {
      const cx = c.x + c.w / 2, cy = c.y + c.h / 2, p = c.side === "l" ? `M192 ${c.ly} H214 L${cx} ${cy}` : c.side === "r" ? `M808 ${c.ly} H786 L${cx} ${cy}` : `M${cx} ${c.ly + (c.side === "t" ? 14 : -14)} V${cy}`;
      return `<path data-line="${c.id}" class="${picked === c.id ? "on" : ""}" d="${p}"/>`;
    }).join("");
    return `<svg class="pad-body" viewBox="0 0 1000 580"><path class="shell" d="${half}"/><path class="shell" d="${half}" transform="translate(1000 0) scale(-1 1)"/><circle class="well" cx="360" cy="224" r="50"/><circle class="well" cx="576" cy="330" r="50"/><circle class="well" cx="424" cy="334" r="58"/><g class="lines">${lines}</g></svg>`;
  },
  // An arc of the knob's travel (270°, from its lower left), as an SVG path
  arc(v) {
    const p = deg => { const r = (deg - 225) * Math.PI / 180; return `${(24 + 21.5 * Math.sin(r)).toFixed(2)} ${(24 - 21.5 * Math.cos(r)).toFixed(2)}`; }, to = 2.7 * v;
    return `M${p(0)} A21.5 21.5 0 ${to > 180 ? 1 : 0} 1 ${p(to)}`;
  },
  paint(root, d, picked, labels) {
    const dev = root.querySelector(".device"); if (!dev) return;
    dev.classList.toggle("held", d.held); dev.classList.toggle("icons", labels === "icons");
    d.controls.forEach(c => {
      const e = dev.querySelector(`.c[data-c="${c.id}"]`), a = Live.action(d, c), l = Live.light(d, c), v = Live.level(d, c), on = picked === c.id;
      e.classList.toggle("on", on); e.classList.toggle("has", !!a && !d.held);
      if (c.type === "knob") {
        e.querySelector(".ring").setAttribute("d", this.arc(100)); e.querySelector(".val").setAttribute("d", v ? this.arc(v) : "");
        e.querySelector(".cap").style.rotate = 2.7 * v - 135 + "deg"; e.style.setProperty("--lamp", a && a.lamp && LIGHTS[a.lamp].on ? LIGHTS[a.lamp].color : "var(--primary)");
      }
      if (c.type === "wheel") e.querySelector(".grip").style.top = 84 - v * .8 + "%";
      if (c.type === "pad" || c.type === "btn") { e.dataset.light = l ? l.how : ""; e.style.setProperty("--light", l ? l.color : "transparent"); }
      const run = a && a.id === "claude" && !d.held ? Live.run(d, c) : null;
      const words = d.held ? "" : run ? run.name.split(":")[0] : a && a.id === "claude" ? "No run" : shortName(a);
      const lab = c.type === "pad" ? e.querySelector(".lab") : dev.querySelector(`[data-l="${c.id}"]`);
      if (lab) {
        const html = (a && !d.held ? Desk.icon(a.icon) : "") + `<em>${esc(words || (c.side ? (d.held ? c.name : "No action") : ""))}</em>`;
        if (lab.dataset.was !== html) { lab.dataset.was = html; lab.innerHTML = html; }
        lab.classList.toggle("on", on); lab.classList.toggle("none", !a || d.held);
      }
      const line = dev.querySelector(`[data-line="${c.id}"]`); if (line) { line.classList.toggle("on", on); line.classList.toggle("none", !a || d.held); }
    });
    const lcd = dev.querySelector(".lcd");
    if (lcd) { const [a, b] = d.held ? ["Studio", "Glass Harbour"] : Live.said[d.id]; lcd.children[0].textContent = a; lcd.children[1].textContent = b; }
  },
};
