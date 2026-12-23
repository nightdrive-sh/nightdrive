pragma Singleton
import QtQuick
import Quickshell

// Another Nightdrive computer's screen in a window (#5058, `nightdrive connect`, config/connect): which computers can be
// shown, for Tailscale's menu (its Screens, plugins/tailscale/TailscaleScreens.qml) and the Launcher's "Connect to NAME"
// (plugins/tailscale/ConnectLevels.qml), and the ones connecting now. The list is `connect --json`'s, which reads
// Tailscale's status and files here only (known.py): no computer is asked over the network to fill it.
// A connect runs with --detach: the session goes on by itself, so a menu closing or Quickshell restarting never ends it,
// and its "Connecting" and error come as notifications. Here it is only waited on, for the row's dots.
// A computer has one window (#5059): open() again brings it forward, and close() ends it (`connect close NAME`); the list
// says which are open here (open), for the ✕ on its row (#5402). `viewing` is only those, any computer connect was given
// (one in ~/.ssh/config only, too), and asks nobody: the bar's screen menu polls it (ScreenshareMenu.qml, #5826).
Singleton {
    id: c

    readonly property string cmdPath: Quickshell.env("HOME") + "/.local/bin/nightdrive"
    property var machines: []       // connect --json's: [{ name, os, online, connect, desktop, … }], as last read
    property var connecting: ({})   // { name: true }
    property var viewing: []        // connect viewing --json's: [{ name, output, since, open }]
    property var closing: ({})      // { name: true } from close() till its session has ended (a few seconds)
    signal opened(string name)      // its window came: the menu that asked closes

    function read() { listProc.reread() }
    // On a timer: a slow read (Tailscale not answering) is let finish, where read() would drop each one for the next
    function poll() { listProc.running = true }
    function readViewing() { viewingProc.reread() }

    // The computers whose screen can be shown: one's own that are on, and known to have Nightdrive's desktop (a server
    // has none)
    readonly property var screens: machines.filter(x => x.connect && x.desktop)

    function isConnecting(name) { return connecting[name] === true }
    function isOpen(name) { return machines.some(x => x.name === name && x.open) }
    // Its session is on but its window still to come, whoever started it (a terminal, before Quickshell restarted)
    function isComing(name) { return machines.some(x => x.name === name && x.connecting === true) }
    // Only forward, where open() would start a new session if its window went since the list was read
    function show(name) { showProc.createObject(c, { machine: name }).running = true }
    function isClosing(name) { return closing[name] === true }
    function setClosing(name, on) {
        const next = Object.assign({}, closing)
        if (on) next[name] = true; else delete next[name]
        closing = next
    }
    function close(name) {
        if (isClosing(name)) return
        setClosing(name, true)
        closeProc.createObject(c, { machine: name }).running = true
    }
    function setConnecting(name, on) {
        const next = Object.assign({}, connecting)   // a new object, so what is bound to it follows
        if (on) next[name] = true; else delete next[name]
        connecting = next
    }
    function open(name) {
        if (isConnecting(name)) return
        setConnecting(name, true)
        openProc.createObject(c, { machine: name }).running = true
    }

    Sh {
        id: listProc
        command: [c.cmdPath, "connect", "--json"]
        onResult: text => { try { c.machines = JSON.parse(text).machines || [] } catch (e) { c.machines = [] } }
    }
    Sh {
        id: viewingProc
        command: [c.cmdPath, "connect", "viewing", "--json"]
        onResult: text => { try { c.viewing = JSON.parse(text).viewing || [] } catch (e) { c.viewing = [] } }
    }
    Component {
        id: openProc
        Sh {
            property string machine: ""
            // Through sh, which always starts: a command that can't be started gives no result, and the button would
            // wait on. The error's notification is connect's own
            command: ["sh", "-c", 'exec "$0" connect "$1" --detach --json', c.cmdPath, machine]
            onResult: text => {
                let r = {}
                try { r = JSON.parse(text.trim().split("\n").pop()) } catch (e) {}
                c.setConnecting(machine, false)
                if (r.opened) c.opened(machine)
                c.read()   // open now: the ✕ on its row
                destroy()
            }
        }
    }
    Component {
        id: showProc
        Sh {
            property string machine: ""
            command: ["sh", "-c", 'exec "$0" connect show "$1" --json', c.cmdPath, machine]
            onResult: text => {
                let r = {}
                try { r = JSON.parse(text.trim().split("\n").pop()) } catch (e) {}
                if (r.error) Quickshell.execDetached(["notify-send", "-a", "Connect", "-i", "video-display", "--",
                                                      "Couldn't show " + machine + "'s screen", r.error])
                destroy()
            }
        }
    }
    Component {
        id: closeProc
        Sh {
            property string machine: ""
            command: ["sh", "-c", 'exec "$0" connect close "$1" --json', c.cmdPath, machine]
            // An error (it didn't end, or it had closed already) as a notification: the menu that asked is gone
            onResult: text => {
                let r = {}
                try { r = JSON.parse(text.trim().split("\n").pop()) } catch (e) {}
                if (r.error) Quickshell.execDetached(["notify-send", "-a", "Connect", "-i", "video-display", "--",
                                                      "Couldn't close " + machine + "'s screen", r.error])
                else c.machines = c.machines.map(x => x.name === machine ? Object.assign({}, x, { open: false, connecting: false }) : x)   // at once
                if (!r.error && c.viewing.some(v => v.name === machine)) {
                    c.viewing = c.viewing.filter(v => v.name !== machine)   // at once
                    c.readViewing()   // a read begun before it closed is dropped
                }
                c.setClosing(machine, false)
                c.read()
                destroy()
            }
        }
    }
}
