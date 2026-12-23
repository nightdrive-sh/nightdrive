import qs

// Sound: the volumes, the output and the microphone (the launcher's SoundLevels, the top bar's Sound menu: SoundState)
SettingsPage {
    id: page
    function read() { snd.refresh() }
    SoundState { id: snd; active: page.active; levels: true }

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
                detail: snd.btMicBusy === d.card ? "Switching…" : snd.btMicFailed === d.card ? "Didn’t switch" : "Headset mode" }))) }
    })
}
