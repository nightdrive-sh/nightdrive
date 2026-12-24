import QtQuick
import Quickshell
import qs.prefs
import "prefs/Steps.js" as Steps

// The launcher's Settings › Sound and its Headphones page: the top bar's VolumeMenu, OutputList and HeadphonesMenu as
// launcher rows, so the launcher doesn't hand over to a menu. Headphones is here too because it is Sound's sublevel and
// its headphones are one of Sound's outputs. Launcher.qml asks it like its other Levels files (levels, titles, parents,
// items, activate, footer, entered), for the volume sliders (setSlider, stepSlider), the outputs (sinks: AirPlay speakers
// in the launcher's search) and soundRefresh when it opens. Split from SystemLevels.qml (#1937).
Item {
    id: s
    property var launcher: null

    readonly property var levels: ["sound", "headphones"]
    readonly property var titles: ({ sound: "Settings › Sound", headphones: "Sound › Headphones" })
    readonly property var parents: ({ sound: "settings", headphones: "sound" })
    readonly property string level: launcher ? launcher.level : ""
    readonly property bool shown: launcher !== null && launcher.open && levels.indexOf(level) >= 0

    function hint(t) { return [{ kind: "hint", name: t }] }
    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "hint" ? "" : r.name, extra: r.extra || "" } }
    function sel() { if (launcher) launcher.keepSelection() }   // a refresh rebuilds the rows: keep the selected one

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "slider") return "Left+Right: " + cur.name.toLowerCase() + "  ·  Enter: mute on/off"
        if (cur.kind === "sounddev") return "Enter: use this"
        if (cur.kind === "btmic") return "Enter: switch to headset mode and use this"
        if (cur.kind === "hpdev") return "Enter: " + (cur.current ? "disconnect" : "use as output")
        if (cur.kind === "hpmode") return cur.trailGlyph ? "" : "Enter: switch"
        return ""
    }
    function opened() {}
    function entered(level) {
        if (level === "sound") soundRefresh()
        if (level === "headphones") head.read()
    }
    function shiftActivate(item) {}

    function items(level, q) {
        if (level === "sound") return { all: soundRows().map(row) }
        if (level === "headphones") return { all: hpRows().map(row) }
        return []
    }

    // Enter on a row. Returns true when the row was one of ours.
    function activate(it) {
        if (it.kind === "slider") { sel(); it.key === "mic" ? snd.toggleMicMute() : snd.toggleMute(); return true }
        if (it.kind === "sounddev") {
            sel()
            const src = snd.sources.find(x => x.id === it.id), d = snd.sinks.find(x => x.id === it.id)
            if (d) snd.useOutput(d); else snd.pick(src || { id: it.id }, src !== undefined)
            return true
        }
        if (it.kind === "btmic") { snd.useBtMic(it.card); return true }
        if (it.kind === "hpdev") {
            sel()
            if (it.current) head.disconnect(); else head.use()
            return true
        }
        if (it.kind === "hpmode") { sel(); head.setAnc(it.name); return true }
        return false
    }

    // ---- Sliders (Sound): ←/→ and the row's slider call these ----
    function sliderValue(key) { return key === "mic" ? snd.micVolume : snd.volume }
    function setSlider(key, v) {
        sel()
        if (key === "mic") snd.setMicVolume(v); else snd.setVolume(v)
    }
    function stepSlider(key, dir) { setSlider(key, Steps.next(sliderValue(key), dir)) }

    // ================= Sound (SoundState.qml, as VolumeMenu and OutputList) =================
    SoundState {
        id: snd
        active: s.shown && s.level === "sound"
        levels: true
        onChanging: s.sel()
    }
    readonly property alias sinks: snd.sinks   // AirPlay speakers in the launcher's search
    function soundRefresh() { snd.refresh() }
    function soundRows() {
        const pct = v => Math.round(v * 100) + "%"
        const r = [{ kind: "header", name: "Output" },
                   { kind: "slider", key: "volume", name: "Volume", value: snd.volume, dimmed: snd.muted, extra: "mute",
                     glyph: snd.muted || snd.volume === 0 ? "volume-x" : snd.volume < 0.34 ? "volume" : snd.volume < 0.67 ? "volume-1" : "volume-2",
                     summary: snd.muted ? "muted" : pct(snd.volume) }]
        for (const d of snd.sinks)
            r.push({ kind: "sounddev", id: d.id, name: d.name, glyph: snd.icon(d, false), trailGlyph: d.current ? "check" : undefined,
                     summary: snd.refused.includes(d.node) ? "no audio (Apple bug)" : d.airplay && !d.current ? "AirPlay" : undefined,
                     extra: "output speakers" + (d.airplay ? " airplay" : "") })
        r.push({ kind: "header", name: "Microphone" },
               { kind: "slider", key: "mic", name: "Microphone", value: snd.micVolume, dimmed: snd.micMuted, extra: "mute input",
                 glyph: snd.micMuted ? "mic-off" : "mic", summary: snd.micMuted ? "muted" : pct(snd.micVolume) })
        for (const d of snd.sources)
            r.push({ kind: "sounddev", id: d.id, name: d.name, glyph: snd.icon(d, true), trailGlyph: d.current ? "check" : undefined,
                     summary: d.bt ? "headset mode" : undefined, extra: "input microphone" })
        for (const d of snd.btMics)
            r.push({ kind: "btmic", card: d.card, name: d.name, glyph: "headphones", extra: "input microphone headphones",
                     summary: snd.btMicBusy === d.card ? "switching…" : snd.btMicFailed === d.card ? "didn't switch" : "headset mode" })
        r.push({ kind: "header", name: "More" })
        // Bluetooth headphones' own page (modes, battery, equalizer), while they are connected
        const bt = snd.sinks.find(d => d.bt)
        if (bt) r.push({ kind: "nav", name: "Headphones", glyph: "headphones", target: "headphones", summary: bt.name, extra: "headphones airpods noise" })
        // What plays while you dictate, and which microphones dictation takes with the lid closed (DictationLevels.qml)
        r.push({ kind: "nav", name: "Dictation", glyph: "mic", target: "dictation", extra: "dictation microphone lid closed music pause while dictating" })
        r.push({ kind: "action", name: "Sound settings…", glyph: "settings", cmd: ["pavucontrol"] })
        return r
    }

    // ================= Headphones (as in HeadphonesMenu: prefs/HeadphonePrefs.qml) =================
    HeadphonePrefs {
        id: head
        active: s.shown && s.level === "headphones"
        onChanging: s.sel()
        onTurned: TopBar.refresh("headphones")
    }
    readonly property alias hp: head.info
    function hpRows() {
        if (!hp.sink) return hint("No headphones connected")
        const r = [{ kind: "hpdev", name: hp.name, glyph: "headphones", current: !!hp.default, summary: hp.codec || undefined,
                     trailGlyph: hp.default ? "check" : undefined }]
        if (head.batteries.length > 0) r.push({ kind: "header", name: "Battery" })
        for (const b of head.batteries)
            r.push({ kind: "battery", name: b.name, value: b.level / 100, charging: !!b.charging, dimmed: !!b.stale, low: b.low,
                     glyph: b.charging ? "zap" : b.where === "ear" ? "ear" : "battery-medium", summary: head.batteryText(b) })
        if (head.hasAnc) {
            r.push({ kind: "header", name: "Listening mode" })
            for (const m of head.ancModes)
                r.push({ kind: "hpmode", name: m, glyph: head.ancIcon(m), trailGlyph: hp.anc === m ? "check" : undefined })
        }
        r.push({ kind: "header", name: "More" })
        if (hp.airpods) r.push({ kind: "action", name: "AirPods settings…", glyph: "settings", cmd: ["qs", "ipc", "call", "airpods", "open"] })
        r.push({ kind: "menu", name: "Equalizer…", glyph: "sliders-horizontal", target: "headphones", summary: head.eqOn ? hp.preset : "off" })
        return r
    }
}
