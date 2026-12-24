import Quickshell
import qs
import qs.prefs

// Sound: the volumes, the output and the microphone (the launcher's SoundLevels, the top bar's Sound menu: SoundState),
// dictation (DictationLevels) and the connected headphones (the top bar's Headphones menu)
SettingsPage {
    id: page
    function read() { snd.refresh(); dict.read(); head.read() }
    SoundState { id: snd; active: page.active; levels: true }
    DictationPrefs { id: dict; active: page.active }
    HeadphonePrefs {
        id: head
        active: page.active && page.inside === "headphones"
        // The bar's icon at once, not at its next read
        onTurned: Quickshell.execDetached(["qs", "ipc", "call", "bar", "refreshModule", "headphones"])
    }
    // Connected or gone while the page shows
    readonly property string headphones: (snd.sinks.find(d => d.bt) || {}).node || ""
    onHeadphonesChanged: if (active) head.read()
    Settled { id: limit; from: head.maxVolume; onSave: v => head.setMax(v) }

    readonly property var hp: head.info
    readonly property var headRows: !head.there ? [{ id: "none", kind: "info", name: "No headphones connected", glyph: "headphones", note: "Connect them on the Bluetooth page" }] : [
            { id: "use", kind: "action", name: hp.name, glyph: "headphones", mark: hp.default ? "check" : "", text: hp.codec || "", run: () => { if (!hp.default) head.use() },
              note: hp.default ? "In use" : "Sound plays from another output. Enter plays it here" }]
        .concat(head.batteries.map(b => ({ id: "battery:" + b.key, kind: "info", name: b.name, section: "Battery", danger: b.low, text: head.batteryText(b),
                glyph: b.charging ? "zap" : b.where === "ear" ? "ear" : "battery-medium" })),
            head.hasAnc || head.headset ? [
                head.hasAnc ? { id: "listening-mode", kind: "choice", name: "Listening mode", glyph: head.ancIcon(hp.anc), section: "Sound", value: hp.anc, off: head.ancPending !== "",
                    text: head.ancPending !== "" ? "Switching…" : hp.anc, note: hp.ancControlled ? undefined : "Pick the mode set on the headphones: the equalizer follows it",
                    options: head.ancModes.map(m => ({ id: m, name: m, glyph: head.ancIcon(m) })), pick: m => head.setAnc(m) } : null,
                head.headset ? { id: "use-for", kind: "choice", name: "Use for", glyph: head.headset.mode === "headset" ? "mic" : "music", section: "Sound", value: head.headset.mode,
                    off: head.modePending !== "", text: head.modePending !== "" ? "Switching…" : undefined, note: head.modeFailed ? "It didn’t switch" : undefined,
                    options: head.uses.map(u => ({ id: u.mode, name: u.name, glyph: u.icon, detail: u.detail })), pick: m => head.setMode(m) } : null].filter(r => r) : [],
            [{ id: "equalizer", kind: "choice", stay: true, name: "Equalizer", glyph: "sliders-horizontal", section: "Sound", value: head.eqOn ? hp.preset : "Off",
               note: hp.default ? undefined : "Heard once they are in use", pick: p => head.setPreset(p),
               options: [{ id: "Off", name: "Off", glyph: "volume-2" }].concat(head.presets.map(p => ({ id: p, name: p, glyph: head.presetOf(p).icon, detail: head.presetOf(p).detail }))) },
             { id: "volume-limit", kind: "slider", name: "Volume limit", glyph: "volume-2", section: "Sound", value: limit.value, text: limit.value >= 1 ? "Off" : undefined,
               note: "Never louder", set: v => limit.set(head.limitStep(v)) }],
            hp.airpods ? [{ id: "airpods", kind: "action", opens: true, name: "AirPods settings…", glyph: "settings", section: "More",
                run: () => Quickshell.execDetached(["qs", "ipc", "call", "airpods", "open"]) }] : [],
            [{ id: "easyeffects", kind: "action", opens: true, name: "EasyEffects…", glyph: "audio-lines", section: "More", run: () => Quickshell.execDetached(["easyeffects"]) },
             { id: "disconnect", kind: "action", name: "Disconnect", glyph: "unplug", section: "More", run: () => head.disconnect() }])

    controls: ({
        "volume": { kind: "slider", off: !snd.volumeRead, value: snd.volume, muted: snd.muted, set: v => snd.setVolume(v), toggle: () => snd.toggleMute(),
            glyph: snd.muted || snd.volume === 0 ? "volume-x" : "volume-2" },
        "sound-output": { kind: "list", none: "No outputs", rows: snd.sinks.map(d => ({
            id: d.node, name: d.name, glyph: snd.icon(d, false), on: d.current, pick: () => snd.useOutput(d),
            detail: snd.refused.includes(d.node) ? "No audio (Apple bug)" : d.airplay ? "AirPlay" : "" })) },
        "microphone": { kind: "slider", off: !snd.micRead, value: snd.micVolume, muted: snd.micMuted, set: v => snd.setMicVolume(v), toggle: () => snd.toggleMicMute(),
            glyph: snd.micMuted ? "mic-off" : "mic" },
        "sound-input": { kind: "list", none: "No microphones", rows: snd.sources.map(d => ({
                id: d.node, name: d.name, glyph: snd.icon(d, true), on: d.current, pick: () => snd.pick(d, true), detail: d.bt ? "Headset mode" : "" }))
            .concat(snd.btMics.map(d => ({ id: d.card, name: d.name, glyph: "headphones", on: false, pick: () => snd.useBtMic(d.card),
                detail: snd.btMicBusy === d.card ? "Switching…" : snd.btMicFailed === d.card ? "Didn’t switch" : "Headset mode" }))) },

        "dictation-media": { kind: "choice", value: dict.media.mode, pick: v => dict.setMedia(v), note: dict.mediaSubs[dict.media.mode],
            options: dict.media.modes.map(m => ({ id: m.id, name: m.name, glyph: dict.mediaGlyphs[m.id] })) },
        "dictation-mics": { kind: "page", text: dict.first ? dict.first.label : dict.order.length ? "None now" : "",
            rows: dict.order.map(o => ({ id: o.kind, name: o.name, glyph: dict.glyphs[o.kind] || "mic", note: o.connected.join(", ") || "None now",
                on: o.on, set: on => dict.setMic(o.kind, on), move: d => dict.move(o.kind, d) })) },

        "headphones": { kind: "page", text: !head.seen ? "" : head.there ? hp.name : "Not connected", off: !head.there, rows: headRows }
    })
}
