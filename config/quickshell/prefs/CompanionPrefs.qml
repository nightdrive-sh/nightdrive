import QtQuick
import Quickshell
import qs

// Companion, the phone's and tablet's web app over Tailscale (docs/companion.md, config/companion): on or off (bin/companion on|off, as
// `nightdrive companion`), and the address to open there
Scope {
    id: p
    property bool active: false             // it shows: read again and again
    // bin/companion status --json: { state: on|off, running, url, tailscale }
    property string state: ""               // "" = not read yet
    property bool running: false
    property string url: ""
    property bool tailscale: false
    property string message: ""             // what on or off said when it failed
    signal changing()                       // something that shows is about to change
    readonly property string bin: Quickshell.env("HOME") + "/.local/bin/companion"
    readonly property bool on: state === "on"
    readonly property string openSaid: "Open it in the browser, then add it to the home screen"
    readonly property string what: "Your Claude Code sessions and dictation on a phone or tablet, over Tailscale"

    function read() { statusProc.running = true }
    // Shown at once and queued: a quick second press acts on the new state and isn't lost (#4755)
    function set(on) {
        message = ""
        state = on ? "on" : "off"
        writer.write([bin, state])
    }

    Timer { interval: 3000; repeat: true; running: p.active; onTriggered: p.read() }
    Sh {
        id: statusProc
        command: [p.bin, "status", "--json"]
        onResult: text => {
            if (writer.busy) return   // a read between two changes would move the switch back for a moment
            let j
            try { j = JSON.parse(text) } catch (e) { j = {} }
            const st = j.state || "", run = !!j.running, u = j.url || "", ts = !!j.tailscale
            if (st === p.state && run === p.running && u === p.url && ts === p.tailscale) return
            p.changing()
            p.state = st; p.running = run; p.url = u; p.tailscale = ts
        }
    }
    Writes {
        id: writer
        name: "companion"
        onWritten: (job, text, code) => {
            p.changing()
            if (code !== 0) p.message = text.trim().split("\n").pop().replace(/^companion: /, "") || "It didn’t turn"
            if (!busy) statusProc.reread()
        }
    }
}
