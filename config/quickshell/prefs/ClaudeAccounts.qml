import QtQuick
import Quickshell
import qs
import "Lasting.js" as Lasting

// The Claude Code accounts on this computer (topbar/scripts/claude-accounts), each on or off (#5230). One turned off (while
// its subscription has lapsed) has no bar icon, isn't offered where an account is chosen and isn't counted in usage; its
// sign-in and sessions stay. The default (~/.claude) is always on.
Scope {
    id: w
    property var list: []                  // claude-accounts --all --json: [{ name, dir, default, signedIn, plan, off }], the default first
    property string error: ""              // what the last on/off said when it failed
    readonly property bool busy: setProc.running
    readonly property string busyName: busy ? setProc.name : ""
    readonly property var offNames: list.filter(a => a.off).map(a => a.name)
    readonly property string summary: offNames.length ? offNames.join(", ") + " off" : list.length + " on"
    signal changing()                      // something that shows is about to change
    signal turned()                        // one was turned on or off: the bar's icon goes by it

    function read() { listProc.reread() }
    function set(name, on) {
        if (busy) return
        setProc.name = name
        // A name is letters, digits, - and _ (claude-accounts' clean()): safe in the script as it is
        setProc.script = 'set -- "$HOME/.local/bin/nightdrive" claude accounts ' + (on ? "on " : "off ") + name + "\n" + Lasting.RUN
        setProc.running = true
    }
    // On the account's own row, why it didn't change
    function says(a) { return error !== "" && a.name === setProc.name ? error : about(a) }
    function about(a) {
        const plan = a.plan ? a.plan.charAt(0).toUpperCase() + a.plan.slice(1) : ""
        return a.default ? "The default (~/.claude): always on"
             : a.off ? "Off: no bar icon, not offered for new sessions; its sessions stay"
             : [plan, a.signedIn ? "" : "not signed in"].filter(t => t).join(" · ") || a.dir
    }
    Sh {
        id: listProc
        command: [Quickshell.env("HOME") + "/.config/topbar/scripts/claude-accounts", "--all", "--json"]
        onResult: text => {
            let v = null
            try { v = JSON.parse(text) } catch (e) { return }
            w.changing()
            if (JSON.stringify(v) !== JSON.stringify(w.list)) w.list = v || []
        }
    }
    Sh {
        id: setProc
        property string name: ""
        onResult: text => {
            w.error = setProc.exitCode === 0 ? "" : text.trim() || "It didn't change"
            w.read()
            w.turned()
        }
    }
}
