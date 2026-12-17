pragma Singleton
import QtQuick
import Quickshell

// The computers `nightdrive wake` has learned (#4826, config/wake) and the ones being woken now, for Tailscale's menu
// (plugins/tailscale/TailscalePeer.qml's Wake, #4832). A wake waits up to 2 minutes for the machine, longer than a menu
// stays open, and a menu's own processes end with it: so it runs here, and its end comes as a notification.
Singleton {
    id: w

    readonly property string cmdPath: Quickshell.env("HOME") + "/.local/bin/nightdrive"
    property var machines: []   // `wake list --json`'s, as last read: a menu opens with them at once
    property var waking: ({})   // { name: true }

    function read() { listProc.reread() }

    // The learned machine a Tailscale one is, or null: its name is what ssh reaches it by, so the MagicDNS name, short
    // or whole. Only one that can be woken from here: on its network, or through its helper
    function find(host, dns) {
        const names = [host, dns].filter(n => n).map(n => n.toLowerCase().replace(/\.$/, ""))
        return machines.find(x => names.indexOf(x.name.toLowerCase()) >= 0 && (x.home || x.via)) || null
    }
    function isWaking(name) { return waking[name] === true }
    function setWaking(name, on) {
        const next = Object.assign({}, waking)   // a new object, so what is bound to it follows
        if (on) next[name] = true; else delete next[name]
        waking = next
    }
    function wake(name) {
        if (isWaking(name)) return
        setWaking(name, true)
        wakeProc.createObject(w, { machine: name }).running = true
    }

    Sh {
        id: listProc
        command: [w.cmdPath, "wake", "list", "--json"]
        onResult: text => { try { w.machines = JSON.parse(text).machines || [] } catch (e) { w.machines = [] } }
    }
    Component {
        id: wakeProc
        Sh {
            property string machine: ""
            // Through sh, which always starts: a command that can't be started gives no result, and the row would wait on
            command: ["sh", "-c", 'exec "$0" wake "$1" --json', w.cmdPath, machine]
            onResult: text => {
                let r = {}
                try { r = JSON.parse(text) } catch (e) {}
                w.setWaking(machine, false)
                w.tell(machine, r)
                destroy()
            }
        }
    }
    function tell(name, r) {
        const note = r.awake ? [name + " is awake", r.already ? "It was on already" : "It answered after " + r.seconds + " s"]
                   : r.sent ? [name + " didn't answer", "It may still be starting, or Wake-on-LAN is off on it"]
                   : [name + " wasn't woken", r.error || "nightdrive wake failed"]
        Quickshell.execDetached(["notify-send", "-a", "Tailscale"].concat(r.awake ? [] : ["-u", "critical"], ["--"], note))
    }
}
