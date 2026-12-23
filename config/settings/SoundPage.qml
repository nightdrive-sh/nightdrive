import qs
import qs.prefs

// Sound: the volumes, the output and the microphone (the launcher's SoundLevels, the top bar's Sound menu: SoundState), and
// dictation (DictationLevels)
SettingsPage {
    id: page
    function read() { snd.refresh(); dict.read() }
    SoundState { id: snd; active: page.active; levels: true }
    DictationPrefs { id: dict; active: page.active }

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
                on: o.on, set: on => dict.setMic(o.kind, on), move: d => dict.move(o.kind, d) })) }
    })
}
