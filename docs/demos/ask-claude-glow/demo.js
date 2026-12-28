// The cards, the phone's home and the controls (index.html says what the demo is about)
"use strict";
const WAYS = [
  ["breath", "Breath", "A halo swells and fades around it."],
  ["orbit", "Orbit", "A light goes round the edge, never stopping."],
  ["sheen", "Sheen", "A streak of light crosses its face now and then."],
  ["pass", "Pass", "The light goes round once, then rests a moment.", true],
];
const q = new URLSearchParams(location.search);
const state = { pick: WAYS.some(w => w[0] === q.get("pick")) ? q.get("pick") : "pass", busy: !q.has("rest"), on: false,
                speed: +q.get("speed") || 1, strength: +q.get("strength") || .8 };

const fab = (way, cls = "live") => `<div class="askfab ${way} ${cls}">${Desk.icon("bot")}<i class="askglow"></i></div>`;
document.getElementById("stage").innerHTML = `
  <div class="phone"><h1>Nightdrive</h1>
    <div class="tiles"><div class="wide">Tasks<small>3 need you</small></div><div class="wide">Today<small>Nothing more today</small></div>
      <div>Mail<small>2 unread</small></div><div>Notes<small>Shopping</small></div><div>Music<small>Paused</small></div><div>Home<small>4 lights on</small></div></div>
    <div class="corner">${fab("", "live picked-fab")}</div></div>
  <div class="side"><div class="cards">${WAYS.map(([id, name, what, best], i) => `
    <div class="card" data-way="${id}"><b>${i + 1} ${name}${best ? "<em>Recommended</em>" : ""}</b><span class="what">${what}</span>
      <div class="big">${fab(id)}</div>
      <div class="pair"><div>${fab(id, "rest")}At rest</div><div>${fab(id)}Working</div></div></div>`).join("")}</div>
    <div class="controls"><button data-key="busy">Working</button><button data-key="on">Listening</button>
      <label>Speed <input type="range" data-var="speed" min=".4" max="2" step=".1"><output></output></label>
      <label>Strength <input type="range" data-var="strength" min=".2" max="1" step=".05"><output></output></label></div></div>`;

const all = s => document.querySelectorAll(s);
function show() {
  for (const f of all(".askfab.live")) { f.classList.toggle("busy", state.busy); f.classList.toggle("on", state.on); }
  const corner = document.querySelector(".picked-fab");
  for (const [id] of WAYS) corner.classList.toggle(id, id === state.pick);
  for (const c of all(".card")) c.classList.toggle("picked", c.dataset.way === state.pick);
  for (const b of all("[data-key]")) b.classList.toggle("lit", state[b.dataset.key]);
  for (const r of all("[data-var]")) {
    r.value = state[r.dataset.var];
    r.nextElementSibling.textContent = r.dataset.var === "speed" ? `${state.speed.toFixed(1)}×` : `${Math.round(state.strength * 100)} %`;
    document.documentElement.style.setProperty(`--${r.dataset.var}`, r.value);
  }
}
for (const c of all(".card")) c.onclick = () => { state.pick = c.dataset.way; show(); };
for (const b of all("[data-key]")) b.onclick = () => { state[b.dataset.key] = !state[b.dataset.key]; show(); };
for (const r of all("[data-var]")) r.oninput = () => { state[r.dataset.var] = +r.value; show(); };
addEventListener("keydown", e => {
  if (WAYS[e.key - 1]) state.pick = WAYS[e.key - 1][0];
  else if (e.key === "w") state.busy = !state.busy;
  else if (e.key === "l") state.on = !state.on;
  else return;
  show();
});
show();
