// The made-up song, its Undo and its transport (no sound: only the time and the meters move).
"use strict";
const Song = (() => {
  const synth = name => ({ preset: name, synth: { ...Presets.LIST.find(p => p.name === name).synth } });
  const fx = (...list) => list.map(([type, preset]) => Effects.make(type, preset));
  const track = (id, name, kind, more) => ({ id, name, kind, volume: 0.8, pan: 0, mute: false, solo: false, effects: [], ...more });
  const song = {
    name: "Night drive", bpm: 104, bars: 16,
    tracks: [
      track(1, "Drums", "drums", { instrument: "808", sound: {}, volume: 0.9, effects: fx(["compressor", "Punchy drums"], ["drive", "Warm"]) }),
      track(2, "Bass", "synth", { ...synth("Bass"), effects: fx(["compressor", "Glue"]) }),
      track(3, "Lead", "synth", { ...synth("Lead"), volume: 0.7, pan: 0.15, effects: fx(["chorus", "Subtle"], ["delay", "Dotted eighths"], ["reverb", "Hall"]) }),
      track(4, "Pad", "synth", { ...synth("Pad"), volume: 0.6, effects: fx(["chorus", "Lush"], ["reverb", "Huge"]) }),
      track(5, "Arp", "synth", { ...synth("Pluck"), volume: 0.55, pan: -0.35, effects: fx(["delay", "Ping-pong"]) }),
      track(6, "Piano", "sampled", { instrument: "Electric piano", sound: {}, volume: 0.65, pan: -0.1, effects: fx(["phaser", "Gentle"], ["reverb", "Room"]) }),
      track(7, "Strings", "synth", { ...synth("Strings"), volume: 0.5, pan: 0.3 }),
    ],
    master: { id: 0, name: "Master", volume: 0.8, effects: fx(["eq", "Brighter"], ["compressor", "Glue"]) },
    picked: 3,
  };
  const INSTRUMENTS = {
    drums: ["808", "909", "Standard", "Room", "Power", "Electronic", "Jazz", "Brush"],
    sampled: ["Grand piano", "Electric piano", "Harpsichord", "Vibraphone", "Church organ", "Nylon guitar", "Upright bass", "Violin", "Choir", "Trumpet", "Flute", "Sitar"],
  };
  // As TrackColors.js: the theme's primary turned round the wheel by the track's id
  const ORDER = [0, 3, 1, 4, 2, 5];
  const colour = t => t.id ? `hsl(${(279 + (ORDER[(t.id - 1) % 6] / 6 + (Math.floor((t.id - 1) / 6) % 2) / 12) * 360) % 360} 75% 68%)` : "#fff";
  const byId = id => id ? song.tracks.find(t => t.id === id) : song.master;

  // ---- Undo: everything changed while any finger is down is one step, ended by the last finger lifted
  const undo = (() => {
    const steps = [];
    let down = 0, before = "";
    const snap = () => JSON.stringify([song.tracks, song.master]);
    return {
      steps,
      begin() { if (down++ === 0) before = snap(); },
      end() { if (--down === 0 && snap() !== before) steps.push(before); },
      back() {
        if (down || !steps.length) return false;
        [song.tracks, song.master] = JSON.parse(steps.pop());
        return true;
      },
    };
  })();
  const change = f => { undo.begin(); f(); undo.end(); };

  // ---- The transport: beats from performance.now(), Record after a bar's count-in
  const play = { on: false, at: 0, since: 0, rec: "", metronome: false };
  const beatsSince = now => (now - play.since) / 60000 * song.bpm;
  function beat(now) {
    if (!play.on) return play.at;
    const b = play.at + beatsSince(now);
    if (play.rec === "count") {
      if (b < play.at + 4) return b - 4;
      play.rec = "on"; play.since += 4 * 60000 / song.bpm;
      return play.at + beatsSince(now);
    }
    return b % (song.bars * 4);
  }
  function start(now) { play.since = now; play.on = true; }
  function stop(now) { play.at = play.rec === "count" ? play.at : Math.floor(beat(now) * 4) / 4; play.on = false; play.rec = ""; }
  // Record: from rest with a count-in, in the middle of playing at once; again ends the take and playing goes on
  function record(now) {
    if (play.rec === "count") return stop(now);
    if (play.rec) { play.rec = ""; return; }
    if (play.on) { play.rec = "on"; return; }
    play.rec = "count"; start(now);
  }
  function toStart(now) { if (play.rec === "count") stop(now); play.at = 0; play.since = now; }

  // ---- The meters: each track's own made-up pattern of 16ths, falling between its notes
  const PATTERN = { 1: "9030703090307352", 2: "8008080080080606", 3: "0000700060507000", 4: "6666666655555555", 5: "5353535353535353", 6: "7000005070000040", 7: "4444555544443333" };
  const audible = t => !t.mute && (t.solo || !song.tracks.some(x => x.solo));
  function level(t, now) {
    if (!play.on || play.rec === "count") return 0;
    if (!t.id) return Math.min(1, Math.max(...song.tracks.map(x => level(x, now))) * 1.15 * t.volume / 0.8);
    if (!audible(t)) return 0;
    const b = beat(now) * 4, p = PATTERN[t.id];
    let v = 0;
    for (let back = 0; back < 6; back++) {
      const i = Math.floor(b) - back;
      v = Math.max(v, +p[((i % 16) + 16) % 16] / 9 * Math.exp(-(b - i) * (t.id === 4 || t.id === 7 ? 0.05 : 0.45)));
    }
    return Math.min(1, v * t.volume);
  }
  return { song, INSTRUMENTS, colour, byId, undo, change, play, beat, start, stop, record, toStart, level, audible };
})();
