"use strict";
const params = new URLSearchParams(location.search);
// Lucide's fingerprint-pattern (1.57.0), its lines from the middle out: the order c draws them in
const LINES = ["M12 10a2 2 0 0 0-2 2c0 1.02-.1 2.51-.26 4", "M14 13.12c0 2.38 0 6.38-1 8.88", "M8.65 22c.21-.66.45-1.32.57-2",
  "M9 6.8a6 6 0 0 1 9 5.2v2", "M5 19.5C5.5 18 6 15 6 12a6 6 0 0 1 .34-2", "M17.29 21.02c.12-.6.43-2.3.5-3.02",
  "M2 12a10 10 0 0 1 18-6", "M21.8 16c.2-2 .131-5.354 0-6", "M2 16h.01"];
const WAYS = { a: "Rises on a match", b: "Breathes, then rises", c: "Drawn line by line" };
const ABOUT = {
  a: "A: dim and still. The right finger draws it light from the bottom up, and the lock opens.",
  b: "B: as A, and while it waits it slowly lightens and dims: it is waiting for a finger.",
  c: "C: as it appears its lines are drawn one by one, and stay light. The right finger makes it glow.",
};
const OPENS = 250;     // ms from the touch to the open lock: the most the build may take
const SHOWS = { icon: "Icon", both: "Icon and text", text: "Text, as now" };

const s = { way: WAYS[params.get("way")] ? params.get("way") : "b", show: SHOWS[params.get("show")] ? params.get("show") : "icon",
            size: Number(params.get("size")) || 32, slow: 1, state: "wait" };
const $ = id => document.getElementById(id);
let timers = [];
const after = (ms, f) => timers.push(setTimeout(f, ms * s.slow));

function draw() {
  const copy = cls => `<svg class="icon ${cls}" viewBox="0 0 24 24">`
    + LINES.map((d, n) => `<path d="${d}" pathLength="1" style="--n:${n}"/>`).join("") + "</svg>";
  const text = s.show === "text" ? "OR TOUCH ID" : "TOUCH ID";
  $("finger").style.setProperty("--slow", s.slow);
  $("finger").style.setProperty("--size", s.size + "px");
  $("finger").innerHTML = (s.show === "text" ? "" : `<div class="print way-${s.way}">${copy("rest")}${copy("lit")}</div>`)
                        + (s.show === "icon" ? "" : `<div class="say">${text}</div>`);
}
const print = () => document.querySelector(".print");
function mark(state) {
  s.state = state;
  if (print()) print().className = `print way-${s.way} ${state}`;
  controls();
}

// --- The states ---
function reset() { timers.forEach(clearTimeout); timers = []; $("lock").classList.remove("open"); $("error").textContent = ""; }
function wait() { reset(); draw(); mark("wait"); }
function hit(stay) {
  if (s.state !== "wait") wait();
  void $("finger").offsetWidth;       // the dim one is drawn first, so that the light has somewhere to start
  mark("hit");
  if (stay) return;
  after(OPENS, () => $("lock").classList.add("open"));
  timers.push(setTimeout(wait, OPENS * s.slow + 1500));
}
function miss() {
  if (s.state !== "wait") wait();
  void $("finger").offsetWidth;
  $("error").textContent = "?NOT RECOGNISED, TRY AGAIN";
  mark("miss");
  after(700, () => mark("wait"));
}
function locked() {
  wait(); void $("finger").offsetWidth;
  $("error").textContent = "?TOO MANY TRIES, TYPE THE PASSWORD";
  mark("locked");
  const say = document.querySelector(".say");
  if (say) say.remove();
}

// --- The strip ---
function controls() {
  const group = (name, items) => `<div class="group"><span>${name}</span>` + items.map(([act, label, lit]) =>
    `<button data-act="${act}" class="${lit ? "lit" : ""}">${label}</button>`).join("") + "</div>";
  $("strip").innerHTML = `<p>${s.show === "text" ? "The text as it is now: nothing moves." : ABOUT[s.way]}</p>`
    + group("Way", Object.keys(WAYS).map((w, i) => ["way:" + w, `${"ABC"[i]} ${WAYS[w]}`, s.way === w && s.show !== "text"]))
    + group("Finger", [["wait", "Waiting", s.state === "wait"], ["hit", "Right", s.state === "hit"],
                       ["miss", "Wrong", s.state === "miss"], ["locked", "Too many", s.state === "locked"]])
    + group("Shown", Object.keys(SHOWS).map(k => ["show:" + k, SHOWS[k], s.show === k]))
    + group("Size", [24, 32, 40].map(n => ["size:" + n, n, s.size === n]))
    + group("Speed", [["slow", "¼", s.slow > 1]]);
}
const ACTS = {
  way: w => { s.way = w; if (s.show === "text") s.show = "icon"; wait(); },
  show: k => { s.show = k; wait(); },
  size: n => { s.size = Number(n); wait(); },
  slow: () => { s.slow = s.slow > 1 ? 1 : 4; wait(); },
  wait, hit: () => hit(), miss, locked,
};
$("strip").addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  b.blur();                            // so that Space is the finger, not this button again
  const [act, value] = b.dataset.act.split(":");
  ACTS[act](value);
});
document.addEventListener("keydown", e => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
  const key = e.key.toLowerCase(), shows = Object.keys(SHOWS);
  const act = { "1": () => ACTS.way("a"), "2": () => ACTS.way("b"), "3": () => ACTS.way("c"), " ": ACTS.hit, m: miss, t: locked, w: wait,
                l: () => ACTS.show(shows[(shows.indexOf(s.show) + 1) % shows.length]), s: ACTS.slow,
                h: () => $("strip").classList.toggle("hidden") }[key];
  if (act) { e.preventDefault(); act(); }
});

if (params.has("bare")) $("strip").classList.add("hidden");
wait();
({ lit: () => hit(true), miss, locked }[params.get("state")] || (() => {}))();
