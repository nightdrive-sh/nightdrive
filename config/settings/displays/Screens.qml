import QtQuick
import Quickshell
import Quickshell.Io

// The screens and their arrangement, as hypr/scripts/arrange gives them (--json), and the changes, which it saves and
// applies (Hyprland reloads) and answers with the new arrangement. One change at a time: those asked for while another
// runs, or while the screens are read, wait their turn, as each step goes on from the one before (#6214). Of a screen's
// drops in a row only the last waits (a drag dropped twice quickly ends where it was dropped last).
Item {
    id: root
    property var screens: []          // [{ id, key, name, kind, w, h, x, y, on, note, away, main }]
    property bool loaded: false
    property string error: ""
    readonly property bool busy: proc.running
    readonly property var desk: screens.filter(s => !s.away)
    readonly property var away: screens.filter(s => s.away)
    property var waiting: []          // the changes' arguments, in order
    signal changed()                  // a change came back applied
    property bool follows: true       // the view is there to be seen

    readonly property string cmd: Quickshell.env("HOME") + "/.config/hypr/scripts/arrange"

    // Asked, not bound: a binding hears of a process just started only a moment later
    function changing() { return waiting.length > 0 || proc.running && proc.isChange }
    function byId(id) { return screens.find(s => s.id === id) || null }
    function refresh() { if (!proc.running) run([]) }
    function move(id, x, y) { run(["move", id, String(Math.round(x)), String(Math.round(y))]) }
    function step(id, side) { run(["step", id, side]) }
    function putAway(id) { run(["away", id]) }
    function bringBack(id) { run(["side", id, "right"]) }
    function makeMain(id) { run(["main", id]) }

    function run(args) {
        if (proc.running) {
            const last = waiting[waiting.length - 1]
            const again = !!last && args[0] === "move" && last[0] === "move" && last[1] === args[1]
            if (args.length) waiting = (again ? waiting.slice(0, -1) : waiting).concat([args])
            return
        }
        proc.isChange = args.length > 0
        proc.command = [cmd, "--json", ...args]
        proc.running = true
    }

    Process {
        id: proc
        property bool isChange: false
        property string last: ""
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    // The same again (the 3 s poll): left alone, so nothing that follows the screens runs for nothing
                    if (text !== proc.last) root.screens = JSON.parse(text).screens
                    proc.last = text
                    root.loaded = true
                    if (proc.isChange) { root.error = ""; root.changed() }
                } catch (e) {}
            }
        }
        stderr: StdioCollector { onStreamFinished: if (text.trim() !== "") root.error = text.trim().replace(/^arrange: /, "") }
        onRunningChanged: if (!running && root.waiting.length) { const a = root.waiting[0]; root.waiting = root.waiting.slice(1); root.run(a) }
    }

    // A screen that comes or goes (a lid, a device connecting) shows by itself
    Timer { interval: 3000; repeat: true; running: root.follows; onTriggered: root.refresh() }
    onFollowsChanged: if (follows) refresh()
    Component.onCompleted: refresh()
}
