// Copied from plugins/studio/app/mix.js on 23.12.2026 (a QML library a page can't load), as Mix here: not kept in step.
"use strict";
const Mix = (() => {
// A track's mix controls, shared by the bottom panel's volume and pan (TrackLevel.qml, #5365) and the Mixer page's
// columns (#5322), so both show and set the same values the same way. Each knob's 0–1 is mapped onto its value's own range (volume goes past 1 for a
// little headroom).
const LIST = [
    { k: "volume", label: "Volume", reset: 0.8, min: 0, max: 1.2 },
    { k: "pan", label: "Pan", reset: 0, min: -1, max: 1, centred: true }
]
// No Reverb or Delay sends (#5382): a track's room and echoes are effects of its own, or the master's

// What a knob shows in its middle while the pointer is on it
function shown(k, v) {
    if (k !== "pan") return String(Math.round(v * 100))
    if (Math.abs(v) < 0.005) return "C"
    return (v < 0 ? "L" : "R") + Math.round(Math.abs(v) * 100)
}

// A meter's 0–1 for a peak sample: −48 dB to 0 dB, as the ear hears loudness rather than the sample's size
const FLOOR_DB = 48
function meter(peak) {
    if (!(peak > 0)) return 0
    return Math.max(0, Math.min(1, 1 + 20 * Math.log(peak) / Math.LN10 / FLOOR_DB))
}
return { LIST, shown, FLOOR_DB, meter };
})();
