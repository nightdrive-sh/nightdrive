import QtQuick
import Quickshell

// The launcher's Settings › Bottom bar (#4548): the bar on or off, its parts (Claude sessions, Quick tasks, Ask Claude)
// and its sound. The choices are BottomBar.qml's and show at once; the sound's is hypr/scripts/sounds'. A part that can't
// show has no switch: its row says what is missing. The root search finds the bar's and the sound's rows too. Launcher.qml asks this
// file like its other Levels files (levels, titles, parents, items, activate, footer, entered).
Item {
    id: b
    property var launcher: null

    readonly property var levels: ["bottombar"]
    readonly property var titles: ({ bottombar: "Settings › Bottom bar" })
    readonly property var parents: ({ bottombar: "settings" })
    readonly property string sounds: Quickshell.env("HOME") + "/.config/hypr/scripts/sounds"
    property string sound: ""              // on | off, "" = not read yet (shown on)

    readonly property string summary: BottomBar.on ? "on" : "off"
    readonly property var parts: [
        { key: "sessions", name: "Claude sessions", glyph: "bot", sub: "Each session, and + for a new one", extra: "claude code chips new session" },
        { key: "quick", name: "Quick tasks", glyph: "list-checks", sub: "An icon for each, while there are any", extra: "tasks later" },
        { key: "ask", name: "Ask Claude", glyph: "message-circle-more", sub: "Off, its icon is in the top bar", extra: "claude bubble" }
    ]
    function partRow(p) {
        const why = BottomBar.missing[p.key]
        const row = { kind: "bottompart", value: p.key, name: p.name, glyph: p.glyph, sub: why || p.sub, extra: p.extra }
        return why ? Object.assign(row, { dimmed: true, missing: true })
                   : Object.assign(row, { switchOn: BottomBar.chosen(p.key), dimmed: !BottomBar.on })
    }
    function rows() {
        const quiet = !BottomBar.sessions
        return [{ kind: "bottombar", name: "Show bottom bar", glyph: "panel-bottom", switchOn: BottomBar.on,
                  sub: parts.every(p => BottomBar.missing[p.key]) ? "Nothing to show without Claude Code or Tasks"
                                                                  : "At the bottom of the main screen", extra: "sessions bar panel hide" }]
            .concat(parts.map(partRow),
                    [{ kind: "bottomsound", name: "Bottom bar sound", glyph: "volume-2", switchOn: sound !== "off", dimmed: quiet,
                       sub: "A Claude session asks you something, or has finished", extra: "sessions bar sound chime notification" }])
    }

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (level !== "bottombar") return ""
        return cur.missing ? "" : cur.kind === "bottomsound" ? "Enter: on/off  ·  Shift+Enter: listen" : "Enter: on/off"
    }
    // The sound is read on each opening too: the root search shows its row
    function opened() { soundProc.running = true }
    function entered(level) { if (level === "bottombar") { Claude.checkInstalled(); soundProc.running = true } }
    function shiftActivate(it) {
        if (it.kind === "bottomsound") Quickshell.execDetached([sounds, "file", Quickshell.env("HOME") + "/.local/share/nightdrive/sounds/sessions/done.wav"])
    }
    function items(level, q) {
        return level === "bottombar" ? { all: rows().map(t => ({ item: t, text: t.name, extra: t.extra })) } : []
    }

    // Stays open: the bar behind the launcher shows the change
    function activate(it) {
        if (it.kind === "bottombar") { launcher.keepSelection(); BottomBar.setOn(!BottomBar.on); return true }
        if (it.kind === "bottompart") {
            if (it.missing) { launcher.shakeNow(); return true }
            launcher.keepSelection()
            BottomBar.setPart(it.value, !BottomBar.chosen(it.value))
            return true
        }
        if (it.kind === "bottomsound") {   // turned on, it plays one to hear it
            launcher.keepSelection()
            sound = it.switchOn ? "off" : "on"
            Quickshell.execDetached(["bash", "-c", '"$1" sessions "$2" && [ "$2" = on ] && "$1" session done', "_", sounds, sound])
            return true
        }
        return false
    }

    Sh {
        id: soundProc
        command: [b.sounds, "sessions"]
        onResult: text => b.sound = text.trim()
    }
}
