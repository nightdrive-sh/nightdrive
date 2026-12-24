import QtQuick
import Quickshell
import qs
import "Lasting.js" as Lasting

// The connected Bluetooth headphones: their battery, listening mode, equalizer, what they are used for and the volume limit.
// ~/.config/topbar/scripts/eq (info, set, toggle, anc, max-volume) and hypr/scripts/bt-mic do the work; the top bar's
// Headphones menu, the launcher's Sound › Headphones and Settings' Sound page show it.
Scope {
    id: h
    property bool active: false     // it shows: read every 2 s
    // eq info: { sink, name, default, battery, codec, preset, presets, ancModes, anc, ancControlled, maxVolume, airpods }, {} without any
    property var info: ({})
    property bool seen: false
    signal changing()               // something that shows is about to change
    signal turned()                 // a change is written: the bar's icon may differ
    readonly property string eq: Quickshell.env("HOME") + "/.config/topbar/scripts/eq"
    readonly property string btMic: Quickshell.env("HOME") + "/.config/hypr/scripts/bt-mic"
    readonly property bool there: !!info.sink

    function read() { if (!infoProc.running) infoProc.running = true; if (!stateProc.running) stateProc.running = true }
    // Every 0.4 s while a picked listening mode is on its way to the headphones
    Timer { interval: h.ancPending !== "" ? 400 : 2000; repeat: true; running: h.active; triggeredOnStart: true; onTriggered: h.read() }

    // ---- The output ----
    function use() { if (there) { Quickshell.execDetached(["pactl", "set-default-sink", info.sink]); soon.restart() } }
    function disconnect() { Quickshell.execDetached([eq, "disconnect"]); soon.restart() }
    Timer { id: soon; interval: 800; onTriggered: h.read() }

    // ---- Battery: AirPods per pod and case (hypr/scripts/headphones-ctl), other headphones the level BlueZ reports ----
    readonly property var pods: (info.airpods && info.airpods.pods) || ({})
    readonly property var podRows: ["left", "right", "case"].filter(k => pods[k]).map(k => Object.assign({ key: k }, pods[k]))
    // [{ key: left | right | case | "", name, level, charging, stale, where, low }]
    readonly property var batteries: (podRows.length ? podRows : /^\d+$/.test(info.battery || "") ? [{ key: "", level: parseInt(info.battery) }] : [])
        .map(b => Object.assign({}, b, { name: ({ left: "Left", right: "Right", case: "Case", "": "Battery" })[b.key],
                                         low: b.level < 20 && !b.charging && !b.stale }))
    function podStatus(p) {
        if (p.key === "case") return p.stale ? "earlier" : p.charging ? "charging" : ""
        return { ear: "in ear", out: "out", case: "in case" }[p.where] || ""
    }
    // "83% · in ear"
    function batteryText(b) {
        const where = b.charging && b.key !== "case" ? "charging" : podStatus(b)
        return b.level + "%" + (where ? " · " + where : "")
    }

    // ---- Listening mode: Sony headphones and AirPods switch to it and report it; for others it only tells the EQ which
    // measurement to use (headphones measured in several modes, config/easyeffects/headphones.example.tsv) ----
    readonly property var ancIcons: ({ "Noise cancelling": "ear-off", "Adaptive": "sparkles", "Transparency": "ear", "Passive": "mic-audio-lines" })
    // The known ones first in that order, others after them
    function ordered(list, known) {
        const k = Object.keys(known), at = x => { const i = k.indexOf(x); return i < 0 ? 99 : i }
        return (list || []).slice().sort((a, b) => at(a) - at(b) || a.localeCompare(b))
    }
    readonly property var ancModes: ordered(info.ancModes, ancIcons)
    readonly property bool hasAnc: ancModes.length > 1
    function ancIcon(mode) { return ancIcons[mode] || "headphones" }
    // Picked here, until the headphones report it; gives up after 10 s
    property string ancPending: ""
    Timer { id: ancGiveUp; interval: 10000; onTriggered: h.ancPending = "" }
    function setAnc(mode) {
        if (info.anc === mode || ancPending !== "") return
        ancPending = mode; ancGiveUp.restart()
        write(["anc", mode])
    }

    // ---- Use for: music mode (A2DP: the best quality, no microphone) or headset mode (HFP: their microphone, plainer sound) ----
    property var states: []
    readonly property var uses: [{ mode: "music", name: "Music", icon: "music", detail: "best quality" }, { mode: "headset", name: "Calls", icon: "mic", detail: "microphone on" }]
    // Their { card, name, mode }, null without a headset mode. bluez_output.<MAC>.<n> -> bluez_card.<MAC>: derived, so it
    // shows as soon as both answers are in, whichever comes last
    readonly property var headset: {
        const mac = ((info.sink || "").match(/^bluez_output\.([0-9A-F_]+)/) || [])[1]
        return (mac && states.find(d => d.card === "bluez_card." + mac)) || null
    }
    property string modePending: ""
    property bool modeFailed: false
    function setMode(mode) {
        if (!headset || headset.mode === mode || modePending !== "") return
        modePending = mode; modeFailed = false
        modeProc.environment = { "BTMIC": btMic, "MODE": mode, "CARD": headset.card }
        modeProc.running = true
    }
    Sh {
        id: stateProc
        command: [h.btMic, "state"]
        onResult: text => { try { h.states = JSON.parse(text) } catch (e) {} }
    }
    Sh {
        id: modeProc
        script: Lasting.script('if [ "$MODE" = headset ]; then "$BTMIC" use "$CARD"; else "$BTMIC" release; fi')
        onResult: () => { h.modeFailed = modeProc.exitCode !== 0; h.modePending = ""; stateProc.reread() }
    }

    // ---- Equalizer: these headphones' own presets (config/easyeffects/build-presets), those made in EasyEffects after them ----
    readonly property var presetInfo: ({ "Neutral": { icon: "audio-lines", detail: "AutoEq" }, "Bass": { icon: "speaker", detail: "more bass" },
                                         "Voice": { icon: "speech", detail: "podcasts, calls" } })
    readonly property var presets: ordered(info.presets, presetInfo)
    readonly property bool eqOn: !!info.preset && info.preset !== "off"
    function presetOf(name) { return presetInfo[name] || { icon: "sliders-horizontal", detail: "" } }
    // "Off": none
    function setPreset(name) { patch({ preset: name === "Off" ? "off" : name }); write(["set", name]) }
    function toggleEq() { write(["toggle"]) }

    // ---- Volume limit: switching to headphones (from a Mac, say) at full volume can be painfully loud; hypr/scripts/
    // bt-audio-follow turns any louder volume down to it. In percent, 100: none ----
    readonly property real maxVolume: (info.maxVolume || 100) / 100
    function limitStep(v) { return Math.max(0.1, Math.min(1, Math.round(v * 20) / 20)) }     // steps of 5 %, at least 10 %
    function setMax(v) { const pct = Math.round(limitStep(v) * 100); patch({ maxVolume: pct }); write(["max-volume", String(pct)]) }

    function patch(what) { changing(); info = Object.assign({}, info, what) }
    // One at a time, in order: `eq set` can take over a second (it starts EasyEffects), so a volume limit or a listening mode
    // right after a preset waits its turn (#4762)
    function write(args) { writer.write([eq].concat(args)) }
    Writes {
        id: writer
        name: "headphones"
        onWritten: if (!busy) { infoProc.reread(); h.turned() }
    }
    Sh {
        id: infoProc
        command: [h.eq, "info"]
        onResult: text => {
            if (writer.busy) return             // the read after the last change says it
            let v
            try { v = JSON.parse(text) } catch (e) { return }
            h.seen = true
            if (v.anc === h.ancPending) h.ancPending = ""
            if (JSON.stringify(v) === JSON.stringify(h.info)) return
            h.changing()
            h.info = v
        }
    }
}
