// What the controls do and show: a turn or a press acting on data.js's made-up desk, each pad's colour as it would be
// lit, and Claude's runs going from state to state by themselves.
"use strict";
const Live = {
  said: { launchkey: ["Nightdrive", "Ready"], xbox: ["", ""] }, // the last thing done, as the Launchkey's own display says it
  turned: { pitch: 50, mod: 20 }, // controls with no action still turn
  action(d, c) { return ACTION[d.map[c.id]] || null; },
  // Which run a "Claude run" pad has: the pads take them in order
  run(d, c) {
    const pads = d.controls.filter(x => d.map[x.id] === "claude"); return RUNS[pads.indexOf(c)] || null;
  },
  level(d, c) {
    const a = this.action(d, c); return a && a.level ? LEVELS[a.level] : this.turned[c.id] ?? 0;
  },
  // A pad's light: { color, how } (how: on, dim, pulse, blink), or null when dark
  light(d, c) {
    const a = this.action(d, c);
    // Studio has its own lights: the drum kit's pads in the theme's colour
    if (d.held) return d === LAUNCHKEY && c.type === "pad" ? { color: "#c071eb", how: "dim" } : null;
    if (!a) return null;
    if (a.id === "claude") { const r = this.run(d, c); return r && { color: STATES[r.state][0], how: r.state === "working" ? "pulse" : r.state === "asks" ? "blink" : "on" }; }
    if (a.lamp && a.for === "press") return { color: LIGHTS[a.lamp].color, how: LIGHTS[a.lamp].on ? "on" : "dim" };
    if (a.scene) return { color: SCENES[a.scene], how: "dim" };
    if (a.id === "deck-play") return { color: "#59d66f", how: PLAY.on ? "on" : "dim" };
    return { color: "#c9bdd3", how: "dim" };
  },
  // What an action's thing is at now, for the picker
  now(a) {
    if (a.level) return LEVELS[a.level] + " %";
    if (a.lamp) return LIGHTS[a.lamp].on ? "On" : "Off";
    if (a.id === "deck-play") return PLAY.on ? "Playing" : "Paused";
    if (a.id === "claude") return RUNS.length + " runs";
    return "";
  },
  say(d, a, b) { this.said[d.id] = [a, b]; },
  turn(d, c, by) {
    if (c.for !== "turn") return;
    const a = this.action(d, c), v = Math.max(0, Math.min(100, this.level(d, c) + by));
    if (d.held || !a) { this.turned[c.id] = v; this.say(d, d.held ? "Studio" : c.name, d.held ? "has it" : v + ", no action"); return; }
    LEVELS[a.level] = v; if (a.lamp) LIGHTS[a.lamp].on = v > 0;
    this.say(d, a.name, v + " %");
  },
  // A press; what it did in words, for the toast
  press(d, c) {
    const a = this.action(d, c);
    if (d.held) return `${d.short} is with ${d.owner} now`;
    if (!a) return `Only the signal ${signal(d, c)}`;
    const said = this.act(d, c, a); this.say(d, a.name, said); return `${c.name}: ${said}`;
  },
  act(d, c, a) {
    if (a.nudge) { const [k, by] = a.nudge; LEVELS[k] = Math.max(0, Math.min(100, LEVELS[k] + by)); return `volume ${LEVELS[k]} %`; }
    if (a.lamp) { const l = LIGHTS[a.lamp]; l.on = !l.on; if (a.lamp in LEVELS) LEVELS[a.lamp] = l.on ? LEVELS[a.lamp] || 60 : LEVELS[a.lamp]; return `${a.name} ${l.on ? "on" : "off"}`; }
    if (a.scene) { const on = a.scene !== "off"; Object.values(LIGHTS).forEach(l => { l.on = on; }); LEVELS.study = LEVELS.living = LEVELS.floor = { evening: 40, movie: 12, bright: 100, off: 0 }[a.scene]; return `scene ${a.name}`; }
    if (a.id === "claude") { const r = this.run(d, c); return r ? `opens “${r.name}”` : "no run on this pad"; }
    if (a.id === "deck-play") { PLAY.on = !PLAY.on; return PLAY.on ? `plays ${PLAY.songs[PLAY.song]}` : "paused"; }
    if (a.id === "deck-next" || a.id === "deck-prev") { PLAY.song = (PLAY.song + (a.id === "deck-next" ? 1 : 2)) % 3; PLAY.on = true; return PLAY.songs[PLAY.song]; }
    return a.name.toLowerCase();
  },
  // The runs live on: a script that comes round
  step: 0,
  script: [[1, "working"], [0, "asks"], [3, "ready"], [0, "working"], [2, "working"], [1, "failed"], [3, "working"], [0, "ready"], [1, "working"], [2, "asks"], [0, "working"], [2, "ready"], [1, "asks"]],
  tick() { const [i, s] = this.script[this.step++ % this.script.length]; RUNS[i].state = s; },
};
const signal = (d, c) => `${d.signal}.${c.id.replace(/(\D)(\d+)$/, "$1.$2")}`;
