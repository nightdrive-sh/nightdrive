import QtQuick
import Quickshell

// The machine's sound, read in one place for the Sound menu (VolumeMenu, its two OutputLists), Deck's outputs (an
// OutputList of its own) and the launcher's Settings › Sound (SoundLevels): the outputs and microphones, and with
// `levels` the volumes. Read every second while `active`. pw-dump is ~600 kB of JSON to parse on the UI thread, so
// nothing else reads it (Quickshell's Pipewire module doesn't work with Pipewire 1.6).
// A value is set only when it changed, and changing() comes first: the launcher builds its rows anew from it and keeps its
// selection over that. (A Repeater needs neither: the same plain data leaves its rows as they are.)
Scope {
    id: s
    property bool active: true
    property bool levels: false       // read the volumes and mutes too
    property bool pairable: false     // read the paired Bluetooth headphones that aren't connected too (btList)
    property bool mics: true          // read what bt-mic knows (btMics)
    property bool held: false         // the volume's slider is held: a read doesn't move it
    property bool micHeld: false
    signal changing()

    property real volume: 0
    property bool muted: false
    property bool volumeRead: false   // wpctl has answered: before it, 0 is no volume to step from
    property bool micRead: false
    property real pending: -1         // set here, not yet by wpctl
    property real micVolume: 0
    property bool micMuted: false
    property real micPending: -1

    property var sinks: []            // [{ id, name, node, current, bt, airplay, mac }], in rank's order
    property var sources: []
    property var btList: []           // paired, not connected Bluetooth audio devices: [{ mac, name }]
    property string btBusy: ""        // connecting to this MAC
    property string btFailed: ""      // the last connect to this MAC failed (off, in the case or out of range)
    property string btMakeDefault: "" // connected: make its sink the default as soon as it appears
    // Connected headphones in music mode, which have no microphone then: listed as one anyway, a click switches them to
    // headset mode (hypr/scripts/bt-mic)
    property var btMics: []           // [{ card, name }]
    property string btMicBusy: ""     // switching this card to headset mode
    property string btMicFailed: ""   // the last switch of this card gave no microphone (it stays in music mode)
    // AirPlay speakers that refuse audio (Apple TV / HomePod since OS 27, Apple bug FB24452968, docs/known-issues.md):
    // asked every 30 s, and airplay-check asks the device itself every 10 min, so the error disappears by itself once
    // Apple fixes it
    property var refused: []          // [node.name]
    property real probedAt: 0
    readonly property string btMic: Quickshell.env("HOME") + "/.config/hypr/scripts/bt-mic"
    readonly property string airplayCheck: Quickshell.env("HOME") + "/.config/hypr/scripts/airplay-check"
    property int tick: 0
    property string lastDump: ""

    // What one read found, together: a changing() for each value would have the launcher keep the selection the first one's
    // new rows had already lost
    function put(found) {
        const keys = Object.keys(found).filter(k => JSON.stringify(found[k]) !== JSON.stringify(s[k]))
        if (keys.length === 0) return
        s.changing()
        for (const k of keys) s[k] = found[k]
    }
    function refresh() {
        if (s.levels) { volProc.running = true; micProc.running = true }
        dumpProc.running = true
        if (s.mics && !btMicProc.running) btMicProc.running = true
        // bluetoothctl is slower than pw-dump: every 3 s is enough
        if (s.pairable && s.tick++ % 3 === 0 && !btProc.running) btProc.running = true
    }
    onActiveChanged: if (active) refresh(); else lastDump = ""
    Timer { interval: 1000; repeat: true; running: s.active; onTriggered: s.refresh() }
    Timer { id: soon; interval: 150; onTriggered: s.refresh() }   // after a change of ours

    // ---- Volumes ----
    function setVolume(v) { volume = v; pending = v; if (!apply.running) apply.start() }
    function setMicVolume(v) { micVolume = v; micPending = v; if (!apply.running) apply.start() }
    function toggleMute() { muted = !muted; mute("@DEFAULT_AUDIO_SINK@") }
    function toggleMicMute() { micMuted = !micMuted; mute("@DEFAULT_AUDIO_SOURCE@") }
    function mute(target) { Quickshell.execDetached(["wpctl", "set-mute", target, "toggle"]); soon.restart() }
    // A dragged slider's values, at most every 60 ms
    Timer {
        id: apply; interval: 60
        onTriggered: {
            if (s.pending >= 0) Quickshell.execDetached(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", s.pending.toFixed(2)])
            if (s.micPending >= 0) Quickshell.execDetached(["wpctl", "set-volume", "@DEFAULT_AUDIO_SOURCE@", s.micPending.toFixed(2)])
            s.pending = -1; s.micPending = -1
        }
    }
    // wpctl get-volume's answer: { volume, muted }, or null
    function level(text) {
        const r = text.match(/Volume:\s*([\d.]+)(\s*\[MUTED\])?/)
        return r ? { volume: parseFloat(r[1]), muted: !!r[2] } : null
    }
    Sh {
        id: volProc
        command: ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"]
        onResult: text => {
            const v = s.level(text)
            if (v) s.volumeRead = true
            if (v && !s.held && s.pending < 0) { s.put({ volume: v.volume, muted: v.muted }) }
        }
    }
    Sh {
        id: micProc
        command: ["wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@"]
        onResult: text => {
            const v = s.level(text)
            if (v) s.micRead = true
            if (v && !s.micHeld && s.micPending < 0) { s.put({ micVolume: v.volume, micMuted: v.muted }) }
        }
    }

    // ---- Outputs and microphones ----
    // The same kinds together: the machine's own devices (MacBook Pro …, then Built-in …), Bluetooth headphones, other
    // wired ones (USB, HDMI), then AirPlay speakers; alphabetically within each. OutputList puts the headphones a click
    // connects between them (3).
    function rank(d) {
        return /^MacBook Pro/i.test(d.name) ? 0 : /^Built-in/i.test(d.name) ? 1 : d.bt ? 2 : d.airplay ? 5 : 4
    }
    function icon(d, source) {
        return d.bt || /head|buds|airpods/i.test(d.name) ? "headphones" : source ? "mic"
             : /macbook|built-in|laptop/i.test(d.name) ? "laptop" : /tv|display|monitor/i.test(d.name) ? "tv" : "speaker"
    }
    // Makes a device the default. A microphone that isn't the headphones': the headphones go back to music mode
    function pick(d, source) {
        if (source && !d.bt)
            Quickshell.execDetached(["bash", "-c", 'wpctl set-default "$1" && "$2" release', "_", String(d.id), s.btMic])
        else Quickshell.execDetached(["wpctl", "set-default", String(d.id)])
        soon.restart()
    }
    // An output picked from a list: an AirPlay speaker that refuses audio says so
    function useOutput(d) {
        pick(d, false)
        if (d.airplay) Quickshell.execDetached([airplayCheck, "notify", d.node])
    }
    Sh {
        id: dumpProc
        command: ["pw-dump"]
        onResult: text => {
            if (text !== s.lastDump && s.readDump(text) && s.active) s.lastDump = text   // not kept while nothing shows it
            if (s.active) s.probeAirplay()
        }
    }
    function readDump(text) {
        let objs
        try { objs = JSON.parse(text) } catch (e) { return false }
        const def = {}
        for (const ob of objs) {
            if (ob.type !== "PipeWire:Interface:Metadata") continue
            for (const e of (ob.metadata || [])) if (/^default\.audio\.(sink|source)$/.test(e.key) && e.value) def[e.key] = e.value.name
        }
        const out = { "Audio/Sink": [], "Audio/Source": [] }
        for (const ob of objs) {
            if (ob.type !== "PipeWire:Interface:Node") continue
            const p = (ob.info || {}).props || {}, node = p["node.name"], list = out[p["media.class"]]
            if (!list || /^easyeffects_/.test(node)) continue   // EasyEffects' virtual device, not a real one
            list.push({ id: ob.id, name: p["node.description"] || node, node: node, bt: /^bluez_/.test(node),
                        current: node === def[p["media.class"] === "Audio/Sink" ? "default.audio.sink" : "default.audio.source"],
                        airplay: /^raop_sink\./.test(node),   // PipeWire's AirPlay speakers (RAOP)
                        mac: (p["api.bluez5.address"] || "").toUpperCase() })
        }
        for (const k in out) out[k].sort((a, b) => s.rank(a) - s.rank(b) || a.name.localeCompare(b.name))
        s.put({ sinks: out["Audio/Sink"], sources: out["Audio/Source"] })
        s.makeDefault()
        return true
    }
    function probeAirplay() {
        const air = s.sinks.filter(d => d.airplay).map(d => d.node)
        if (air.length === 0 || probe.running || Date.now() - s.probedAt < 30000) return
        s.probedAt = Date.now()
        probe.command = [s.airplayCheck, "refused"].concat(air)
        probe.running = true
    }
    Sh { id: probe; onResult: text => s.put({ refused: text.split("\n").filter(l => l !== "") }) }

    // ---- Bluetooth headphones ----
    function btConnect(d) {
        if (s.btBusy !== "") return
        s.btBusy = d.mac; s.btFailed = ""
        btConnectProc.environment = { "MAC": d.mac }
        btConnectProc.running = true
    }
    // The headphones just connected become the output as soon as their sink is there
    function makeDefault() {
        const node = "bluez_output." + s.btMakeDefault.replace(/:/g, "_")
        const d = s.btMakeDefault === "" ? undefined : s.sinks.find(x => x.node.startsWith(node))
        if (d) { s.btMakeDefault = ""; s.pick(d, false) }
    }
    Sh {
        id: btProc
        // Audio Sink UUID = headphones / speakers. Without bluetoothd (the sandbox, a VM) bluetoothctl aborts or hangs.
        // Anchored: newer BlueZ also prints per-bearer lines ("LE.Connected: no") for a device connected over BR/EDR
        script: 'systemctl is-active -q bluetooth 2>/dev/null || exit 0\n' +
                'bluetoothctl devices Paired | sed "s/\\x1b\\[[0-9;]*m//g" | while read -r _ mac name; do\n' +
                '  info=$(bluetoothctl info "$mac")\n' +
                '  grep -Eq "^\\s*Connected: no" <<<"$info" && grep -q "UUID: Audio Sink" <<<"$info" && echo "$mac|$name"\n' +
                'done'
        onResult: text => s.put({ btList: text.split("\n").filter(l => l.indexOf("|") > 0)
                                               .map(l => ({ mac: l.slice(0, 17), name: l.slice(18) }))
                                               .sort((a, b) => a.name.localeCompare(b.name)) })
    }
    Sh {
        id: btConnectProc
        script: 'bluetoothctl connect "$MAC"'
        onResult: text => {
            if (btConnectProc.exitCode === 0) { s.btMakeDefault = s.btBusy; s.makeDefault() } else s.btFailed = s.btBusy
            s.btBusy = ""
            btProc.running = true
            s.refresh()
        }
    }
    function useBtMic(card) {
        if (s.btMicBusy !== "") return
        s.changing()
        s.btMicBusy = card; s.btMicFailed = ""
        btMicUse.environment = { "BTMIC": s.btMic, "CARD": card }
        btMicUse.running = true
    }
    Sh {
        id: btMicProc
        command: [s.btMic, "list"]
        onResult: text => { let v = []; try { v = JSON.parse(text) } catch (e) {} s.put({ btMics: v }) }
    }
    Sh {
        id: btMicUse
        script: '"$BTMIC" use "$CARD"'
        onResult: text => {
            s.changing()
            s.btMicFailed = btMicUse.exitCode !== 0 ? s.btMicBusy : ""
            s.btMicBusy = ""
            s.refresh()
        }
    }
}
