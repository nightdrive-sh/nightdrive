import QtQuick
import Quickshell.Io

// Claude's suggestions for For you (lib/suggest.py, #5742): what was said, and the podcasts it brought. One question at a
// time: another asked meanwhile takes its place.
Item {
    id: root
    required property var store
    property string said: ""                // the words the rows are for, or being asked
    property var rows: []                   // podcasts as the search's, with why and newest (an episode, its feed in it)
    property bool asked: false              // an answer came for `said`
    property string trouble: ""
    readonly property bool asking: said !== "" && !asked
    property int turn: 0                    // each question's own: a stopped one's end isn't the answer to the next

    function ask(words) {
        words = words.trim()
        if (!words || asking && words === said) return
        said = words
        rows = []
        trouble = ""
        asked = false
        turn++
        if (proc.running) proc.signal(15); else begin()
    }
    function clear() { said = ""; rows = []; trouble = ""; asked = false; turn++; if (proc.running) proc.signal(15) }
    // As it was before a reload; a question under way is asked again
    function put(k) {
        if (!k || !k.said) return
        if (k.asked) { said = k.said; rows = k.rows; trouble = k.trouble; asked = true } else ask(k.said)
    }
    function begin() {
        proc.turn = turn
        proc.command = store.command.concat(["suggest", "--json", "--", said])
        proc.running = true
    }
    Process {
        id: proc
        property int turn
        stdout: StdioCollector { id: out }
        onExited: {
            if (!root.asking) return
            if (turn !== root.turn) { Qt.callLater(root.begin); return }
            let d = null
            try { d = JSON.parse(out.text) } catch (e) {}
            root.trouble = Array.isArray(d) ? "" : d && d.error ? d.error : "Claude’s answer didn’t come."
            root.rows = Array.isArray(d) ? d : []
            root.asked = true
        }
    }
    Component.onDestruction: if (proc.running) proc.signal(15)
}
