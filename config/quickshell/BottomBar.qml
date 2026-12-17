pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// The bottom bar's settings (SessionsBar.qml draws it; Settings › Bottom bar, BottomBarLevels.qml, changes them): the bar
// on or off, and each of its parts (#4548). It is on until it is turned off: only a file saying "off" hides it, so someone
// who never chose gets it and someone who turned it off keeps it off.
// A part whose program isn't here (Claude Code, the Tasks plugin) doesn't show, whatever its switch says; `missing` says
// why, for its row. With no part to show there is no bar: it would be an empty strip taking room from the windows.
// Its names before 0.7, the sessions bar, live on in the files: SessionsBar.qml and its parts, claude-sessions-bar, the
// IPC target sessionsbar, and older comments.
Singleton {
    id: bb
    readonly property string stateDir: Quickshell.env("HOME") + "/.local/state/nightdrive"
    readonly property string onFile: stateDir + "/claude-sessions-bar"      // on | off
    readonly property string partsFile: stateDir + "/bottom-bar.json"       // { "hidden": ["quick"] }

    // Off until the file is read, so a bar that is off doesn't flash at each start
    property bool on: false
    property bool partsRead: false
    property var hidden: []                // the parts turned off: sessions, quick, ask

    // Why a part can't show, or ""
    readonly property var missing: ({
        sessions: Claude.installed || Claude.found.length > 0 ? "" : "Claude Code isn’t installed",
        quick: Plugins.has("tasks") ? "" : "Tasks isn’t installed",
        ask: Claude.installed ? "" : "Claude Code isn’t installed"
    })
    function chosen(part) { return hidden.indexOf(part) < 0 }
    function part(name) { return on && partsRead && chosen(name) && missing[name] === "" }
    readonly property bool sessions: part("sessions")    // the chips and the + after them
    readonly property bool quick: part("quick")          // SessionsQuick shows with a quick task only
    readonly property bool ask: part("ask")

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
        path: bb.onFile; watchChanges: true; onFileChanged: reload(); printErrors: false
        onLoaded: bb.on = text().trim() !== "off"
        onLoadFailed: bb.on = true
    }
    FileView {
        id: partsView
        atomicWrites: true
        path: bb.partsFile; watchChanges: true; onFileChanged: reload(); printErrors: false
        onLoaded: {
            let v = null
            try { v = JSON.parse(text()) } catch (e) {}
            const n = v && Array.isArray(v.hidden) ? v.hidden : []
            if (JSON.stringify(n) !== JSON.stringify(bb.hidden)) bb.hidden = n
            bb.partsRead = true
        }
        onLoadFailed: { bb.hidden = []; bb.partsRead = true }
    }
}
