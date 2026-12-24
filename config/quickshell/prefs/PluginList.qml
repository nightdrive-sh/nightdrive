import Quickshell
import qs

// The plugins and apps of plugins.txt and the plugin folders, installed or not, and turning an installed one off (hidden
// from the desktop, its services stopped) and on again: `nightdrive plugins`
Scope {
    id: p
    property var list: null                 // [{ id, name, icon, desc, installed, group, off, external }], null until read
    readonly property var apps: (list || []).filter(a => a.group === "app" && a.installed)     // Nightdrive's own: Mail, Deck
    signal failed(string why)
    readonly property string bin: Quickshell.env("HOME") + "/.local/bin/nightdrive"

    function set(id, on) {
        list = list.map(a => a.id === id ? Object.assign({}, a, { off: !on }) : a)
        writer.write([bin, "plugins", on ? "on" : "off", id])
    }
    function read() { reader.reread() }
    // A line each: id, name, icon, description, default, installer, installed 1/0, group, folder, off 1/0, source repo/external
    Sh {
        id: reader
        command: [p.bin, "plugins"]
        onResult: text => {
            if (writer.busy) return
            p.list = text.split("\n").map(l => l.split("\t")).filter(f => f.length >= 8)
                .map(f => ({ id: f[0], name: f[1], icon: f[2], desc: f[3], installed: f[6] === "1", group: f[7], off: f[9] === "1", external: f[10] === "external" }))
        }
    }
    Writes {
        id: writer
        name: "plugins"
        onWritten: (job, text, code) => {
            if (code !== 0) p.failed(text.trim().split("\n").pop() || "It didn't turn")
            if (!busy) p.read()
        }
    }
}
