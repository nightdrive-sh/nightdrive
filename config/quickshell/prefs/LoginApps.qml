import Quickshell
import qs

// The apps that start at login (hypr/scripts/autostart keeps the list and starts them)
Scope {
    id: p
    property var ids: []                    // foo.desktop
    property bool loaded: false
    readonly property bool busy: writer.busy
    signal failed(string why)
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/autostart"

    function has(id) { return ids.indexOf(id) >= 0 }
    function read() { reader.reread() }
    // At once on screen, then written: by what it is to be, as the other window may have turned it meanwhile
    function set(id, on) {
        ids = ids.filter(x => x !== id).concat(on ? [id] : [])
        writer.write([script, on ? "add" : "remove", id])
    }
    Sh {
        id: reader
        command: [p.script, "list"]
        onResult: text => {
            if (writer.busy) return         // read again once the last is written
            const n = text.split("\n").filter(l => l !== "")
            if (JSON.stringify(n) !== JSON.stringify(p.ids)) p.ids = n
            p.loaded = true
        }
    }
    Writes {
        id: writer
        name: "autostart"
        onWritten: (job, text, code) => {
            if (code !== 0) p.failed(text.trim() || "autostart failed")
            if (!busy) p.read()
        }
    }
}
