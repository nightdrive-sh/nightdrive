import QtQuick
import Quickshell
import qs
import "Lasting.js" as Lasting

// Nightdrive's tools in Claude Code, on or off: its MCP server, added and taken away by `nightdrive mcp install|remove`
Scope {
    id: w
    property var server: null              // `nightdrive mcp status --json --quick`: { claude, server, warnings, … }; null until read
    property bool busy: false              // install or remove still running, or its result not read yet
    property string error: ""              // what it said when it didn't do it
    signal changing()                      // something that shows is about to change
    readonly property bool on: !!(server && server.server)
    readonly property bool claude: !!(server && server.claude)     // Claude Code is here
    readonly property string says: busy ? (on ? "Turning off…" : "Turning on…") : error

    readonly property string nd: Quickshell.env("HOME") + "/.local/bin/nightdrive"
    property var asked: null               // after install (true) or remove (false): its last line, kept if nothing changed
    function read() { readStatus(null) }
    // The switch is the user's yes: install shows its change and asks only in a terminal
    function set(v) {
        if (busy || v === on) return
        changing()
        busy = true; error = ""
        setProc.on = v
        setProc.running = true
    }

    // Reads in order; the one after install or remove carries what was asked (its job), so a read started before that
    // ended (the page opened again) doesn't end the switch's busy: a press then would queue the opposite command (#4755)
    function readStatus(job) { statusProc.run([nd, "mcp", "status", "--json", "--quick"], job) }
    ShQueue {
        id: statusProc
        mergeStderr: false                 // its answer is JSON
        onDone: (job, text) => {
            w.changing()
            try { w.server = JSON.parse(text) } catch (e) { w.server = {} }      // shown as without Claude Code
            if (!job && (setProc.running || w.asked)) return       // still busy: its own read comes after
            // e.g. remove when the server was added by hand: it says so, and the switch stays as it was
            if (job) w.error = w.on === job.on ? "" : job.said
            w.asked = null
            w.busy = false
        }
    }
    Sh {
        id: setProc
        property bool on: false
        script: 'set -- "$HOME/.local/bin/nightdrive" mcp ' + (on ? "install" : "remove") + " --yes\n" + Lasting.RUN
        onResult: text => {
            w.asked = { on: setProc.on, said: text.trim().split("\n").pop() || "It didn't change" }
            w.readStatus(w.asked)
        }
    }
}
