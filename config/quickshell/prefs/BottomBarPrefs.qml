import QtQuick
import Quickshell
import Quickshell.Io
import qs

// The bottom bar's settings: the bar on or off, each of its parts (#4548), and its sound (hypr/scripts/sounds). It is on
// until it is turned off: only a file saying "off" hides it, so someone who never chose gets it and someone who turned it
// off keeps it off. BottomBar.qml has them for the bar and the launcher, Settings' Appearance page its own.
Scope {
    id: p
    // Told by who uses this, as the shell knows it already: Claude Code is installed, or a session of it runs
    property bool claude: false
    property bool sessionsRun: false
    readonly property string stateDir: Quickshell.env("HOME") + "/.local/state/nightdrive"
    readonly property string onFile: stateDir + "/claude-sessions-bar"      // on | off
    readonly property string partsFile: stateDir + "/bottom-bar.json"       // { "hidden": ["quick"] }

    // Off until the file is read, so a bar that is off doesn't flash at each start
    property bool on: false
    property bool partsRead: false
    property var hidden: []                // the parts turned off: sessions, new, quick, ask
    readonly property var parts: [
        { key: "sessions", name: "Claude sessions", glyph: "bot", sub: "Each session, a click goes to its window", extra: "claude code chips" },
        { key: "new", name: "New session button", glyph: "plus", sub: "The + after the sessions: today’s tasks and a new session", extra: "claude code plus add start" },
        { key: "quick", name: "Quick tasks", glyph: "list-checks", sub: "An icon for each, while there are any", extra: "tasks later" },
        { key: "ask", name: "Ask Claude", glyph: "bot", sub: "Off, its icon is in the top bar", extra: "claude robot" }
    ]

    readonly property string noSessions: claude || sessionsRun ? "" : "Claude Code isn’t installed"
    // Why a part can't show, or ""
    readonly property var missing: ({
        sessions: noSessions,
        new: noSessions,
        quick: Plugins.has("tasks") ? "" : "Tasks isn’t installed",
        ask: claude ? "" : "Claude Code isn’t installed"
    })
    readonly property string about: parts.every(t => missing[t.key]) ? "Nothing to show without Claude Code or Tasks" : "At the bottom of the main screen"
    function chosen(part) { return hidden.indexOf(part) < 0 }
    // The + is a part of the sessions (#6358): with them off its switch has nothing to turn, and keeps its choice for later
    function usable(part) { return part !== "new" || chosen("sessions") }
    function shows(part) { return on && partsRead && chosen(part) && usable(part) && missing[part] === "" }

    // Shown at once here, then saved (the file's watch brings the same back). Atomic (a half-written file would read as
    // "on" for a moment) and in-process, so quick changes land in order: a bash per save shared one .tmp (#4762)
    function save(view, text) { view.setText(text + "\n") }
    function setOn(v) { on = v; save(onView, v ? "on" : "off") }
    function setPart(name, v) {
        hidden = hidden.filter(n => n !== name).concat(v ? [] : [name])
        save(partsView, JSON.stringify({ hidden: hidden }))
    }
    FileView {
        id: onView
        atomicWrites: true
        path: p.onFile; watchChanges: true; onFileChanged: reload(); printErrors: false
        onLoaded: p.on = text().trim() !== "off"
        onLoadFailed: p.on = true
    }
    FileView {
        id: partsView
        atomicWrites: true
        path: p.partsFile; watchChanges: true; onFileChanged: reload(); printErrors: false
        onLoaded: {
            let v = null
            try { v = JSON.parse(text()) } catch (e) {}
            const n = v && Array.isArray(v.hidden) ? v.hidden : []
            if (JSON.stringify(n) !== JSON.stringify(p.hidden)) p.hidden = n
            p.partsRead = true
        }
        onLoadFailed: { p.hidden = []; p.partsRead = true }
    }

    // A Claude session's question or finish. Turned on, it plays one to hear it
    property string sound: ""              // on | off, "" = not read yet (shown on)
    readonly property string soundAbout: "When a Claude session asks or has finished"
    readonly property string sounds: Quickshell.env("HOME") + "/.config/hypr/scripts/sounds"
    function readSound() { soundProc.read() }
    function setSound(v) {
        soundProc.changed()
        sound = v ? "on" : "off"
        Quickshell.execDetached(["bash", "-c", '"$1" sessions "$2" && [ "$2" = on ] && "$1" session done', "_", sounds, sound])
    }
    function listen() { Quickshell.execDetached([sounds, "file", Quickshell.env("HOME") + "/.local/share/nightdrive/sounds/sessions/done.wav"]) }
    Reading { id: soundProc; command: [p.sounds, "sessions"]; onFound: text => p.sound = text.trim() }
}
