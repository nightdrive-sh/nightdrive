// What the demo knows: the actions of the first version (#5353) and what they act on, the two devices as data (each
// control's place on the drawing, in units of a 1000 wide device) and the actions they start with. All made up.
"use strict";

// What a knob or a slider turns, 0–100. `light`: its lamp's colour, shown while it is on.
const LEVELS = {
  sys: 48, deck: 70, call: 60, screen: 80, desk2: 65, study: 64, living: 30, floor: 45,
};
// What a pad turns on and off
const LIGHTS = {
  study: { on: true, color: "#ffc46b" }, living: { on: false, color: "#ff9a5c" }, floor: { on: true, color: "#8fb7ff" }, shelf: { on: true, color: "#ff6fae" },
};
const SCENES = { evening: "#ff8a3d", movie: "#5b6cff", bright: "#fff1d6", off: "#6a6074" };
// Claude's runs in the order they started: each pad with "Claude run" takes the next one. State: working, asks, ready, failed
const RUNS = [
  { name: "Mail: search by sender", state: "working" }, { name: "Notes: tables", state: "asks" }, { name: "Deck: gapless", state: "ready" }, { name: "Files: rename many", state: "working" },
];
const STATES = { working: ["#a45cff", "Working"], asks: ["#ff9e3d", "Asks you"], ready: ["#59d66f", "Ready"], failed: ["#ff4d64", "Failed"] };
const PLAY = { on: true, song: 0, songs: ["Glass Harbour", "Slow Orbit", "Paper Lanterns"] };

// An action: for: which controls can have it (turn: a knob, wheel; press: a pad, button; move: a stick)
const ACTIONS = [
  { id: "vol-sys", group: "Volume", name: "System volume", short: "System", icon: "volume-2", for: "turn", level: "sys" },
  { id: "vol-deck", group: "Volume", name: "Deck’s volume", short: "Deck", icon: "music", for: "turn", level: "deck" },
  { id: "vol-call", group: "Volume", name: "A call’s volume", short: "Call", icon: "phone", for: "turn", level: "call" },
  { id: "vol-up", group: "Volume", name: "Volume up", icon: "volume-2", for: "press", nudge: ["sys", 5] },
  { id: "vol-down", group: "Volume", name: "Volume down", icon: "volume-1", for: "press", nudge: ["sys", -5] },
  { id: "br-screen", group: "Brightness", name: "Built-in display", short: "Built-in", icon: "sun", for: "turn", level: "screen" },
  { id: "br-desk", group: "Brightness", name: "Desk display", short: "Desk display", icon: "monitor", for: "turn", level: "desk2" },
  { id: "dim-study", group: "Home Assistant: dim a light", name: "Study light", icon: "lightbulb", for: "turn", level: "study", lamp: "study" },
  { id: "dim-living", group: "Home Assistant: dim a light", name: "Living room", icon: "lightbulb", for: "turn", level: "living", lamp: "living" },
  { id: "dim-floor", group: "Home Assistant: dim a light", name: "Floor lamp", icon: "lightbulb", for: "turn", level: "floor", lamp: "floor" },
  { id: "claude", group: "Claude", name: "Claude run", icon: "bot", for: "press", pad: true, about: "Lights as the run’s state, a press opens it. Each such pad takes the next run." },
  { id: "li-study", group: "Home Assistant: a light on and off", name: "Study light", icon: "lightbulb", for: "press", lamp: "study" },
  { id: "li-living", group: "Home Assistant: a light on and off", name: "Living room", icon: "lightbulb", for: "press", lamp: "living" },
  { id: "li-floor", group: "Home Assistant: a light on and off", name: "Floor lamp", icon: "lightbulb", for: "press", lamp: "floor" },
  { id: "li-shelf", group: "Home Assistant: a light on and off", name: "Shelf strip", icon: "lightbulb", for: "press", lamp: "shelf" },
  { id: "sc-evening", group: "Home Assistant: a scene", name: "Evening", icon: "moon", for: "press", scene: "evening" },
  { id: "sc-movie", group: "Home Assistant: a scene", name: "Movie", icon: "clapperboard", for: "press", scene: "movie" },
  { id: "sc-bright", group: "Home Assistant: a scene", name: "Bright", icon: "sun", for: "press", scene: "bright" },
  { id: "sc-off", group: "Home Assistant: a scene", name: "All off", icon: "power", for: "press", scene: "off" },
  { id: "deck-play", group: "Deck", name: "Play, pause", icon: "play", for: "press" },
  { id: "deck-next", group: "Deck", name: "Next song", short: "Next", icon: "skip-forward", for: "press" },
  { id: "deck-prev", group: "Deck", name: "Previous song", short: "Previous", icon: "skip-back", for: "press" },
  { id: "deck-like", group: "Deck", name: "Like the song", icon: "heart", for: "press" },
  { id: "launcher", group: "Desktop", name: "Launcher", icon: "rocket", for: "press" },
  { id: "win-next", group: "Desktop", name: "Next window", icon: "arrow-right", for: "press" },
  { id: "win-prev", group: "Desktop", name: "Previous window", icon: "arrow-left", for: "press" },
  { id: "ws-next", group: "Desktop", name: "Next workspace", icon: "chevron-right", for: "press" },
  { id: "ws-prev", group: "Desktop", name: "Previous workspace", icon: "chevron-left", for: "press" },
  { id: "enter", group: "Desktop", name: "Open what is picked", short: "Open", icon: "corner-down-left", for: "press" },
  { id: "back", group: "Desktop", name: "Back", icon: "undo-2", for: "press" },
  { id: "move", group: "Desktop", name: "Move in lists", icon: "move", for: "move" },
  { id: "scroll", group: "Desktop", name: "Scroll", icon: "scroll-text", for: "move" },
];
const ACTION = Object.fromEntries(ACTIONS.map(a => [a.id, a]));

// --- The devices. A control: id, name, type (its drawing), for, its place x y w h, `print` what is printed on it,
// `sig` its signal's end. `side` and `ly`: an Xbox control's label beside the body and its height there.
const row = (n, f) => Array.from({ length: n }, (_, i) => f(i));
const btn = (id, name, print, x, y, more) => ({ id, name, type: "btn", for: "press", print, x, y, w: 62, h: 28, ...more });
const LAUNCHKEY = {
  id: "launchkey", name: "Launchkey MK3 25", short: "Launchkey MK3", icon: "keyboard-music", w: 1000, h: 540, owner: "Studio", signal: "launchkey",
  controls: [
    ...row(8, i => ({ id: "knob" + (i + 1), name: "Knob " + (i + 1), type: "knob", for: "turn", x: 183 + i * 76, y: 34, w: 48, h: 48, group: "Knobs" })),
    ...row(16, i => ({ id: "pad" + (i + 1), name: "Pad " + (i + 1), type: "pad", for: "press", x: 172 + (i % 8) * 76, y: i < 8 ? 134 : 202, w: 70, h: 62, group: "Pads" })),
    btn("up", "Up", "chevron-up", 122, 134, { w: 40, h: 62, group: "Buttons", tight: true }), btn("down", "Down", "chevron-down", 122, 202, { w: 40, h: 62, group: "Buttons", tight: true }),
    btn("scene", "▶ by the pads", "chevron-right", 780, 134, { w: 40, h: 62, group: "Buttons", tight: true }), btn("ssm", "Stop, Solo, Mute", "Stop Solo Mute", 780, 202, { w: 40, h: 62, group: "Buttons", tight: true }),
    btn("prev", "Track ◀", "chevron-left", 838, 34, { group: "Transport" }), btn("next", "Track ▶", "chevron-right", 910, 34, { group: "Transport" }),
    btn("capture", "Capture MIDI", "Capture", 838, 92, { group: "Buttons" }), btn("loop", "Loop", "repeat", 910, 92, { group: "Transport" }),
    btn("play", "Play", "play", 838, 150, { group: "Transport" }), btn("stop", "Stop", "square", 910, 150, { group: "Transport" }),
    btn("record", "Record", "circle", 838, 208, { w: 134, group: "Transport" }),
    { id: "pitch", name: "Pitch wheel", type: "wheel", for: "turn", x: 34, y: 312, w: 44, h: 150, group: "Wheels" }, { id: "mod", name: "Mod wheel", type: "wheel", for: "turn", x: 96, y: 312, w: 44, h: 150, group: "Wheels" },
  ],
  start: {
    knob1: "vol-sys", knob2: "vol-deck", knob3: "vol-call", knob4: "br-screen", knob5: "br-desk", knob6: "dim-study", knob7: "dim-living", mod: "",
    pad1: "claude", pad2: "claude", pad3: "claude", pad4: "claude", pad5: "claude", pad6: "claude",
    pad9: "li-study", pad10: "li-living", pad11: "li-floor", pad12: "li-shelf", pad13: "sc-evening", pad14: "sc-movie", pad15: "sc-bright", pad16: "sc-off",
    play: "deck-play", prev: "deck-prev", next: "deck-next",
  },
};
const round = (id, name, print, cx, cy, r, side, ly, more) => ({ id, name, type: "round", for: "press", print, x: cx - r, y: cy - r, w: 2 * r, h: 2 * r, side, ly, group: "Buttons", ...more });
const XBOX = {
  id: "xbox", name: "Xbox controller", short: "Xbox controller", icon: "gamepad-2", w: 1000, h: 580, owner: "a game", signal: "xbox",
  controls: [
    { id: "lt", name: "Left trigger", type: "trigger", for: "press", print: "LT", x: 318, y: 34, w: 84, h: 50, side: "l", ly: 56, group: "Shoulders" }, { id: "rt", name: "Right trigger", type: "trigger", for: "press", print: "RT", x: 598, y: 34, w: 84, h: 50, side: "r", ly: 56, group: "Shoulders" },
    { id: "lb", name: "Left bumper", type: "bumper", for: "press", print: "LB", x: 298, y: 92, w: 128, h: 28, side: "l", ly: 112, group: "Shoulders" }, { id: "rb", name: "Right bumper", type: "bumper", for: "press", print: "RB", x: 574, y: 92, w: 128, h: 28, side: "r", ly: 112, group: "Shoulders" },
    round("guide", "Xbox button", "gamepad-2", 500, 160, 23, "t", 30, { guide: true }),
    round("view", "View", "copy", 456, 222, 13, "l", 168), round("menu", "Menu", "menu", 544, 222, 13, "r", 168), round("share", "Share", "arrow-up", 500, 252, 11, "b", 548),
    { id: "ls", name: "Left stick", type: "stick", for: "move", x: 320, y: 184, w: 80, h: 80, side: "l", ly: 224, group: "Sticks" }, { id: "rs", name: "Right stick", type: "stick", for: "move", x: 536, y: 290, w: 80, h: 80, side: "r", ly: 448, group: "Sticks" },
    { id: "dup", name: "D-pad ▲", type: "dpad", for: "press", print: "chevron-up", x: 409, y: 287, w: 30, h: 32, side: "l", ly: 280, group: "D-pad" }, { id: "dleft", name: "D-pad ◀", type: "dpad", for: "press", print: "chevron-left", x: 377, y: 319, w: 32, h: 30, side: "l", ly: 336, group: "D-pad" },
    { id: "dright", name: "D-pad ▶", type: "dpad", for: "press", print: "chevron-right", x: 439, y: 319, w: 32, h: 30, side: "l", ly: 392, group: "D-pad" }, { id: "ddown", name: "D-pad ▼", type: "dpad", for: "press", print: "chevron-down", x: 409, y: 349, w: 30, h: 32, side: "l", ly: 448, group: "D-pad" },
    round("y", "Y", "Y", 640, 178, 21, "r", 224, { tint: "#f2c94c" }), round("b", "B", "B", 686, 224, 21, "r", 280, { tint: "#ff6b6b" }), round("a", "A", "A", 640, 270, 21, "r", 336, { tint: "#7bd66b" }), round("x", "X", "X", 594, 224, 21, "r", 392, { tint: "#6bb1ff" }),
  ],
  start: {
    guide: "launcher", ls: "move", rs: "scroll", a: "enter", b: "back", x: "deck-play", y: "deck-like", lb: "win-prev", rb: "win-next", lt: "ws-prev", rt: "ws-next",
    dup: "vol-up", ddown: "vol-down", dleft: "deck-prev", dright: "deck-next",
  },
};
const DEVICES = [LAUNCHKEY, XBOX];
DEVICES.forEach(d => { d.map = { ...d.start }; d.held = false; d.by = Object.fromEntries(d.controls.map(c => [c.id, c])); });
