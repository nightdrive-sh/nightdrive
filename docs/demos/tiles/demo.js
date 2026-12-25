// The devices on the desk, what plays on them, and the bottom bar's switches. On a real phone or iPad there is no desk:
// the page is the home.
"use strict";
const params = new URLSearchParams(location.search), stage = document.getElementById("stage");
const bare = matchMedia("(pointer: coarse)").matches && !params.has("show");
const START = {
  phone: [["music", 2], ["calendar", 3], ["mail", 1], ["reader", 1], ["podcasts", 1], ["tasks", 1], ["sessions", 0], ["inbox", 0], ["notes", 0], ["studio", 0]],
  ipad: [["calendar", 4], ["music", 3], ["podcasts", 2], ["reader", 3], ["mail", 1], ["tasks", 1], ["sessions", 1], ["inbox", 0], ["notes", 0], ["studio", 1]],
};
const DEVICE = { phone: [390, 844], ipad: [1180, 820] }, FRAME = 14, homes = {};
const chosen = { show: params.get("show") || "both", ipad: params.get("ipad") || "landscape" };

function add(kind) {
  const start = START[kind].map(s => [...s]);
  for (const one of (params.get("size") || "").split(",").filter(Boolean)) {
    const [id, size] = one.split(":"), at = SIZES.findIndex(s => s.join("x") === size), s = start.find(s => s[0] === id);
    if (s && at >= 0) s[1] = Math.min(at, APP[id].max);
  }
  const slot = document.createElement("div");
  slot.className = `slot ${kind}`;
  slot.innerHTML = `<div class="case"><div class="screen"></div></div>`;
  stage.append(slot);
  const screen = slot.querySelector(".screen");
  if (kind === "ipad" && params.get("panel") === "off") screen.classList.add("no-panel");
  homes[kind] = new Home(screen, start);
  if (params.has("edit")) homes[kind].edit(true);
}

if (bare) {
  document.body.classList.add("bare", "no-topbar", "no-bottombar");
  add(Math.min(innerWidth, innerHeight) <= 600 ? "phone" : "ipad");
} else {
  add("phone"); add("ipad");
  const switches = [["show", [["both", "Both"], ["phone", "Phone"], ["ipad", "iPad"]]], ["ipad", [["landscape", "Landscape"], ["upright", "Upright"]]]];
  const draw = () => {
    Desk.bottom.left.innerHTML = switches.map(([k, all]) => `<div class="choice"><span>${k === "show" ? "Show" : "iPad"}</span>${all.map(([v, name]) =>
      `<button class="${chosen[k] === v ? "on" : ""}" data-k="${k}" data-v="${v}">${name}</button>`).join("")}</div>`).join("")
      + `<div class="choice"><button data-k="reset">Reset</button></div>`;
    fit();
  };
  // Each device at its own size, all of it drawn smaller where the desk is
  const fit = () => {
    const on = Object.keys(homes).filter(k => chosen.show === "both" || chosen.show === k);
    const size = k => { const [w, h] = DEVICE[k]; return (k === "ipad" && chosen.ipad === "upright" ? [h, w] : [w, h]).map(n => n + 2 * FRAME); };
    const gap = 40, w = on.reduce((s, k) => s + size(k)[0], 0), h = Math.max(...on.map(k => size(k)[1]));
    const s = Math.min(1, (stage.clientWidth - gap * (on.length + 1)) / w, (stage.clientHeight - 32) / h);
    for (const k of Object.keys(homes)) {
      const slot = stage.querySelector(`.slot.${k}`), [w, h] = size(k), c = slot.firstElementChild;
      slot.hidden = !on.includes(k);
      slot.style.width = `${w * s}px`; slot.style.height = `${h * s}px`;
      c.style.width = `${w}px`; c.style.height = `${h}px`; c.style.transform = `scale(${s})`;
    }
  };
  Desk.bottom.left.addEventListener("click", e => {
    const { k, v } = e.target.closest("button")?.dataset || {};
    if (k === "reset") for (const h of Object.values(homes)) h.reset(); else if (k) chosen[k] = v;
    if (k) draw();
  });
  addEventListener("resize", fit);
  draw();
}

// ---- Music and Podcasts: one at a time, the time passing with no sound ----
const repaint = id => { for (const h of Object.values(homes)) { const t = h.list.find(t => t.id === id); if (t && h.at) h.paint(t, true); } };
function control(id, act) {
  const p = Play[id], n = DATA[id].length;
  if (act === "toggle") { p.on = !p.on; for (const o in Play) if (o !== id && p.on && Play[o].on) { Play[o].on = false; repaint(o); } }
  if (act === "next") { p.at = (p.at + 1) % n; p.sec = 0; }
  if (act === "back") { if (p.sec < 4) p.at = (p.at + n - 1) % n; p.sec = 0; }
  if (act === "less") p.sec = Math.max(0, p.sec - 15);
  if (act === "more") p.sec = Math.min(length(id), p.sec + 30);
  repaint(id);
}
setInterval(() => {
  for (const id in Play) {
    const p = Play[id];
    if (!p.on) continue;
    if (++p.sec >= length(id)) { control(id, "next"); continue; }
    // Only the playhead: a button under a finger stays
    for (const line of document.querySelectorAll(`[data-id="${id}"] .head-line`)) {
      line.querySelector(".t-now").textContent = clock(p.sec);
      line.querySelector(".track i").style.width = `${100 * p.sec / length(id)}%`;
    }
  }
}, 1000);

// ?dot: the finger drawn, for a video
if (params.has("dot")) {
  const d = document.createElement("div");
  d.id = "finger"; document.body.append(d);
  const at = e => { d.style.translate = `${e.clientX}px ${e.clientY}px`; d.classList.toggle("down", e.type !== "pointerup" && e.buttons > 0); };
  for (const n of ["pointermove", "pointerdown", "pointerup"]) addEventListener(n, at, true);
}
