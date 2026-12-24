import QtQuick
import Quickshell
import qs

// VNC Display (plugins/vnc-display): an iPad, a phone or a laptop as a screen of its own. The devices, one's connection, and
// what changes them: the plugin's vnc-display does the work. The password is read only for the device whose page is open
// (cur), and is gone with it. Sizes and words: VncSizes.js.
Scope {
    id: v
    property bool active: false             // it shows: read again and again, as a device connects by itself
    property var devices: []                // list --json: [{ name, output, size, scale, place, workspace, port, on, connected, tailscale, home }]
    property string network: ""             // the network the computer is on now, which --home would add
    property string cur: ""                 // the device whose page is open
    property bool connects: true            // its page shows how it connects: only then is that, and the password, read and kept
    property var info: null                 // its show --json (the password too), null while loading
    property string busy: ""                // a command running: what it is doing
    property var error: null                // the last command's complaint: { of: the device's name, "" for adding, why }
    readonly property var dev: devices.find(d => d.name === cur) || null
    signal changing()                       // something that shows is about to change
    readonly property string script: Quickshell.env("HOME") + "/.local/bin/vnc-display"

    onCurChanged: { info = null; readInfo() }
    // The command by hand: bound to cur, it would still have the old name as onCurChanged runs
    onConnectsChanged: if (!connects) info = null
    function readInfo() { if (cur !== "" && connects) { showProc.command = [script, "show", cur, "--json"]; showProc.reread() } }
    function read() { listProc.reread() }
    function readNetwork() { netProc.running = true }
    function says(of) { return error && error.of === of ? error.why : "" }

    // what: said while it runs; of: the device's name, "" for adding; then(): once it has succeeded. One at a time
    function run(what, of, args, then) {
        if (busy !== "") return false
        changing()
        error = null
        busy = what
        writer.write([script].concat(args), { of: of, then: then || null })
        return true
    }
    // size: a KINDS device or WIDTHxHEIGHT@SCALE. Its display is turned on at once
    function add(size, name, home, then) { return run("Adding…", "", ["add", size, name].concat(home ? ["--home"] : []), then) }
    function resize(name, w, h, scale, then) { return run("Changing the size…", name, ["size", name, w + "x" + h + "@" + scale], then) }
    function turn(name, on) { return run(on ? "Turning the display on…" : "Turning the display off…", name, [on ? "on" : "off", name]) }
    function move(name, workspace, then) { return run("Moving to workspace " + workspace + "…", name, ["workspace", name, String(workspace)], then) }
    function share(name, on) { return run(on ? "Turning Screen Sharing on…" : "Turning Screen Sharing off…", name, ["screen-sharing", name, on ? "on" : "off"]) }
    function remove(name, then) { return run("Removing…", name, ["remove", name], then) }
    function rename(name, to, then) { return run("Renaming…", name, ["rename", name, to], then) }

    Timer { interval: 5000; repeat: true; running: v.active; triggeredOnStart: true; onTriggered: if (!listProc.running) v.read() }
    Writes {
        id: writer
        name: "vnc-display"
        property bool again: false          // how the open one connects may have changed: read once the list has its name
        onWritten: (job, text, code) => {
            v.changing()
            v.busy = ""
            // Its own complaints only: on success the command prints the login, which isn't shown
            if (code !== 0) v.error = { of: job.of, why: text.split("\n").filter(t => t.startsWith("vnc-display: ")).map(t => t.slice(13)).join(" ")
                                                         || "Didn't work: " + text.trim().split("\n").pop() }
            else if (job.then) job.then()
            again = true
            v.read()
        }
    }
    Sh {
        id: listProc
        command: [v.script, "list", "--json"]
        onResult: text => {
            if (v.busy !== "") return           // read again after it
            let d = []
            try { d = JSON.parse(text) } catch (e) {}
            if (writer.again) { writer.again = false; Qt.callLater(v.readInfo) }
            if (JSON.stringify(d) === JSON.stringify(v.devices)) return
            v.changing()
            v.devices = d
        }
    }
    Sh {
        id: showProc
        property string of: ""
        onStarted: of = command[2]
        onResult: text => {
            if (of !== v.cur || v.cur === "" || !v.connects) return        // another page since, or none
            v.changing()
            try { v.info = JSON.parse(text) } catch (e) { v.info = null; v.error = { of: v.cur, why: "vnc-display didn’t say how to connect" } }
        }
    }
    Sh {
        id: netProc
        command: [v.script, "network"]
        onResult: text => { v.changing(); v.network = text.trim() }
    }
}
