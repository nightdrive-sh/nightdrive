// The demo around the app: the two devices on the desk, and in the bottom bar what to show and the choices to make. All of
// it can be given in the address too (index.html), for pictures.
"use strict";
const win = new Device(document.getElementById("window"), "computer"), phone = new Device(document.getElementById("phone"), "phone");
const stage = document.getElementById("stage"), params = new URLSearchParams(location.search);
const CHOICES = [
  { id: "show", name: "Show", options: [["both", "Both"], ["window", "Computer"], ["phone", "Phone"]], set: v => { stage.dataset.show = v; fit(); } },
  { id: "width", name: "Window", options: [["full", "Full"], ["1400", "1400"], ["720", "720"], ["560", "560"], ["420", "420"]], set: v => { win.root.style.width = v === "full" ? "" : v + "px"; win.root.style.flex = v === "full" ? "" : "0 1 auto"; } },
  { id: "net", name: "Phone’s network", options: [["on", "On"], ["off", "Off"]], set: v => { S.net = v === "on"; } },
  { id: "news", name: "New episodes", pick: 1, options: [["list", "By day"], ["cards", "Cards"]] },
  { id: "player", name: "Computer’s player", pick: 1, options: [["bar", "Bar"], ["pane", "At the side"]] },
  { id: "nav", name: "Phone’s pages", pick: 1, options: [["menu", "Under the name"], ["tabs", "Tabs"]] },
  { id: "claude", name: "Claude", pick: 1, options: [["page", "Own page"], ["search", "In Search"]] },
  { id: "files", name: "Downloads", pick: 1, options: [["queue", "Up Next by itself"], ["hand", "By hand"]], set: v => { S.policy = v; } },
];
const chosen = Object.fromEntries(CHOICES.map(c => [c.id, c.options[0][0]]));
function choose(id, v) {
  const c = CHOICES.find(x => x.id === id); if (!c || !c.options.some(o => o[0] === v)) return;
  chosen[id] = v; if (c.pick) Picks[id] = v; if (c.set) c.set(v);
  if (id === "claude" && v === "search") [win, phone].forEach(d => { if (d.page.name === "claude") d.show({ name: "search" }); });
  switches(); Store.changed();
}
function switches() {
  const part = pick => CHOICES.filter(c => !!c.pick === pick).map(c => `<div class="choice"><span>${c.name}</span>${c.options.map(o => `<button class="${chosen[c.id] === o[0] ? "on" : ""}" data-c="${c.id}" data-v="${o[0]}">${o[1]}</button>`).join("")}</div>`).join("");
  Desk.bottom.left.innerHTML = part(false); document.getElementById("picks").innerHTML = part(true);
}
document.addEventListener("click", e => { const b = e.target.closest("[data-c]"); if (b) choose(b.dataset.c, b.dataset.v); });
// The phone keeps its own 390 × 844 and shrinks whole where the screen is lower
function fit() { phone.root.parentElement.style.zoom = Math.min(1, (stage.clientHeight - 4) / 868); }
addEventListener("resize", fit); fit();
addEventListener("keydown", e => {
  if (["Shift", "Control", "Meta", "Alt"].includes(e.key)) return;
  const keys = document.getElementById("keys"), typing = e.target.tagName === "INPUT";
  if (keys.classList.contains("on") || (e.key === "?" && !typing)) { e.preventDefault(); keys.classList.toggle("on"); return; }
  (phone.root.contains(e.target) || chosen.show === "phone" ? phone : win).key(e);
});

CHOICES.forEach(c => { if (params.get(c.id)) choose(c.id, params.get(c.id)); });
if (params.has("still")) Store.freeze();
if (params.get("say")) { win.query = phone.query = params.get("say"); Claude.ask(params.get("say"), true); }
if (params.get("q")) win.query = phone.query = params.get("q");
[["page", win], ["phonepage", phone]].forEach(([k, d]) => {
  const v = params.get(k); if (!v) return; const [name, id] = v.split(":"); if (!Pages[name]) return;
  d.show({ name, pod: POD[id] && id, ep: EP[id] && id }, name === "podcast" || name === "episode");
});
if (params.has("play")) Store.toggle(params.get("play") === "phone" ? "phone" : "computer");
if (params.has("open")) (params.get("open") === "window" ? win : phone).act("open");
switches(); Store.changed();
