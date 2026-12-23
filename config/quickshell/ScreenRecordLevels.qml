import QtQuick
import Quickshell

// The launcher's Tools › Screen Recording (#5762): a region, a window or a display recorded as a video, and its sound:
// the microphone's, the computer's own, both or (as it comes) none. hypr/scripts/screen-record records (⌘⌥R) and reads
// the sound's choice from the shared settings. While it records, Stop recording is there instead of what to record.
// Launcher.qml asks this file like its other Levels files (levels, titles, parents, items, activate, footer, entered).
Item {
    id: r
    property var launcher: null

    readonly property var levels: ["screenrecord"]
    readonly property var titles: ({ screenrecord: "Tools › Screen Recording" })
    readonly property var parents: ({ screenrecord: "tools" })
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/screen-record"
    property bool recording: false

    NdSettings { id: prefs; area: "screen-recording" }
    readonly property bool microphone: prefs.values.microphone === true
    readonly property bool computer: prefs.values.computer_sound === true

    readonly property var toolRow: ({ kind: "nav", name: "Screen Recording", glyph: "video", target: "screenrecord",
                                      extra: "record video capture mp4 stop",
                                      summary: recording ? "recording" : undefined })

    // The pause: the launcher is gone from the screen before the pick, or the recording, begins
    function record(mode) { return ["bash", "-c", "sleep 0.4; exec \"$0\" toggle \"$1\" --by launcher", script, mode] }
    readonly property var actions: recording
        ? [{ kind: "action", name: "Stop recording", glyph: "circle-stop", cmd: [script, "stop"], extra: "end" }]
        : [{ kind: "action", name: "Region", glyph: "crop", cmd: record("region"), extra: "area" },
           { kind: "action", name: "Window", glyph: "app-window", cmd: record("window"), extra: "" },
           { kind: "action", name: "Screen", glyph: "monitor", cmd: record("screen"), extra: "full display" }]
    // Changed while it records, they are the next recording's
    readonly property var sounds: [
        { kind: "recsound", value: "microphone", name: "Record the microphone", glyph: "mic", switchOn: microphone,
          sub: "Your voice, from the default microphone", extra: "sound audio voice mic" },
        { kind: "recsound", value: "computer_sound", name: "Record the computer's sound", glyph: "volume-2", switchOn: computer,
          sub: "What plays from the default output", extra: "sound audio system desktop" }
    ]
    function rows() { return actions.concat(sounds) }

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        return level !== "screenrecord" ? "" : cur.kind === "recsound" ? "Enter: on/off" : recording ? "" : "⌘⌥R or the red dot in the top bar stops it"
    }
    // Asked on each opening: the root search shows these rows too
    function opened() { statusProc.running = true }
    function entered(level) { if (level === "screenrecord") statusProc.running = true }
    function items(level, q) {
        if (level !== "screenrecord") return []
        return q === "" ? actions.concat([{ kind: "header", name: "Sound" }], sounds)
                        : { all: rows().map(t => ({ item: t, text: t.name, extra: t.extra })) }
    }
    function activate(it) {
        if (it.kind !== "recsound") return false
        launcher.keepSelection()
        prefs.set({ [it.value]: !it.switchOn })
        return true
    }

    Sh {
        id: statusProc
        command: [r.script, "status"]
        onResult: text => r.recording = text.trim() === "recording"
    }
}
