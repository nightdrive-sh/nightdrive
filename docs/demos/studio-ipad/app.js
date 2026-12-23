// The rest: the header with the transport and the pages, the tracks, the demo's own strip, and the one place that draws.
"use strict";
const App = (() => {
  const $ = id => document.getElementById(id);
  const { song, play, undo } = Song;
  // Icons the desk's kit lacks; the metronome is drawn here, the rest are Lucide's
  const svg = d => `<svg class="icon" viewBox="0 0 24 24">${d}</svg>`;
  const ICON = {
    back: svg('<polygon points="19 20 9 12 19 4 19 20"/><line x1="5" x2="5" y1="19" y2="5"/>'),
    stop: svg('<rect width="14" height="14" x="5" y="5" rx="2" fill="currentColor"/>'),
    play: svg('<polygon points="7 4 20 12 7 20 7 4" fill="currentColor"/>'),
    rec: svg('<circle cx="12" cy="12" r="7" fill="currentColor"/>'),
    metronome: svg('<path d="M8.5 3h7l3.5 18H5z"/><path d="M6 16h12"/><path d="m12 16 7-10"/>'),
  };
  const PAGES = { sound: SoundPage, effects: FxPage, mixer: MixerPage };
  let page = "sound", shown = null, asked = false;

  // ---- The address and what was picked last on this device
  const params = new URLSearchParams(location.search);
  let kept = {};
  try { kept = JSON.parse(localStorage.getItem("studio-ipad") || "{}"); } catch { /* a page from a file may have none */ }
  const want = (k, ok) => [params.get(k), kept[k]].find(v => ok.includes(v));
  Control.opts.grip = want("grip", ["knob", "slider"]) || "slider";
  Control.opts.size = want("size", ["s", "m", "l"]) || "m";
  page = Object.keys(PAGES).includes(params.get("page")) ? params.get("page") : page;
  if (song.tracks.some(t => t.id === +params.get("track"))) song.picked = +params.get("track");
  if (Rows.ROWS.some(r => r.id === params.get("row"))) SoundPage.state.row = params.get("row");
  const keep = () => { try { localStorage.setItem("studio-ipad", JSON.stringify(Control.opts)); } catch { /* as above */ } };

  // ---- Drawing: a change asks for one frame; while playing every frame draws
  function dirty() { if (!asked) { asked = true; requestAnimationFrame(frame); } }
  function frame() {
    asked = false;
    const now = performance.now(), b = Song.beat(now);
    $("play").innerHTML = play.on ? ICON.stop : ICON.play;
    $("play").classList.toggle("on", play.on);
    $("rec").classList.toggle("on", play.rec === "on"); $("rec").classList.toggle("wait", play.rec === "count");
    $("metronome").classList.toggle("on", play.metronome);
    $("metronome").classList.toggle("beat", play.metronome && play.on && ((b % 1) + 1) % 1 < 0.15);
    $("where").textContent = b < 0 ? String(Math.ceil(-b)) : `${Math.floor(b / 4) + 1}.${Math.floor(b % 4) + 1}`;
    $("where").classList.toggle("count", b < 0);
    $("undo").classList.toggle("off", !undo.steps.length);
    for (const c of $("tracks").children) c.classList.toggle("quiet", !Song.audible(Song.byId(+c.dataset.id)));
    shown.draw(now);
    if (play.on) dirty();
  }
  // The large readout falls back to the row's words by itself
  setInterval(() => { if (!play.on) dirty(); }, 500);

  function rebuild() {
    Control.releaseAll();
    document.querySelectorAll("#head .tab").forEach(b => b.classList.toggle("on", b.dataset.page === page));
    // The mixer has every track in it already
    $("tracks").hidden = page === "mixer";
    $("tracks").innerHTML = "";
    for (const t of song.tracks) {
      const b = document.createElement("div");
      b.className = "track" + (t.id === song.picked ? " on" : ""); b.dataset.id = t.id;
      b.innerHTML = `<i style="background:${Song.colour(t)}"></i>${t.name}`;
      Control.tap(b, () => { song.picked = t.id; rebuild(); });
      $("tracks").append(b);
    }
    const box = $("page");
    box.innerHTML = ""; box.className = page;
    shown = PAGES[page].open(box, Song.byId(song.picked));
    shown.lay(); dirty();
  }

  // ---- The header
  $("head").innerHTML = `<div class="hb" id="back" aria-label="To the start">${ICON.back}</div><div class="hb" id="play" aria-label="Play"></div>`
    + `<div class="hb" id="rec" aria-label="Record">${ICON.rec}</div><div class="hb" id="metronome" aria-label="Metronome">${ICON.metronome}</div>`
    + `<div id="where"></div><div id="name">${song.name}</div>`
    + `<div class="seg">${Object.keys(PAGES).map(p => `<div class="tab" data-page="${p}">${p[0].toUpperCase() + p.slice(1)}</div>`).join("")}</div>`
    + `<div class="hb" id="undo" aria-label="Undo">${Desk.icon("undo-2")}</div>`;
  // Play and Record on the finger down, not up: they are timed by hand
  const down = (id, f) => $(id).addEventListener("pointerdown", e => { if (!e.button) { f(performance.now()); dirty(); } });
  down("play", now => play.on ? Song.stop(now) : Song.start(now));
  down("back", Song.toStart);
  down("rec", Song.record);
  down("metronome", () => { play.metronome = !play.metronome; });
  Control.tap($("undo"), () => { if (undo.back()) rebuild(); });
  document.querySelectorAll("#head .tab").forEach(b => { Control.tap(b, () => { page = b.dataset.page; rebuild(); }); });

  // ---- The demo's strip: what is to be picked
  $("demo").innerHTML = `<b>Demo</b><span>Size</span><div class="seg" data-k="size"><div data-v="s">S</div><div data-v="m">M</div><div data-v="l">L</div></div>`
    + `<span>Grip</span><div class="seg" data-k="grip"><div data-v="knob">Knob</div><div data-v="slider">Slider</div></div>`
    + `<em>Double tap puts a control back</em>`;
  const strip = () => document.querySelectorAll("#demo [data-v]").forEach(b => b.classList.toggle("on", Control.opts[b.parentNode.dataset.k] === b.dataset.v));
  document.querySelectorAll("#demo [data-v]").forEach(b => {
    Control.tap(b, () => { Control.opts[b.parentNode.dataset.k] = b.dataset.v; keep(); strip(); Control.size(); rebuild(); });
  });

  // Safari zooms with two fingers whatever the viewport says, and two fingers are what this page is for
  for (const n of ["gesturestart", "gesturechange"]) document.addEventListener(n, e => e.preventDefault(), { passive: false });
  document.addEventListener("contextmenu", e => e.preventDefault());
  addEventListener("resize", () => { shown.lay(); dirty(); });
  Control.touched(el => shown.touched(el));
  return { dirty, rebuild, start() { strip(); Control.size(); rebuild(); } };
})();
App.start();
