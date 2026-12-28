import Quickshell
import qs

// Which app opens links, mail, folders, images… (hypr/scripts/default-apps, nightdrive defaults)
Scope {
    id: p
    property var kinds: null                // default-apps --json: [{ key, name, glyph, more, current, apps }], null until read
    signal changing()                       // the kinds are about to change
    signal loaded()
    signal failed(string why)
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/default-apps"

    function find(key) { return (kinds || []).find(k => k.key === key) || null }
    // At once on screen; read again once written, as one choice may bring another (a text editor opens code too)
    function set(key, id) {
        changing()
        kinds = kinds.map(k => k.key === key ? Object.assign({}, k, { current: k.apps.find(a => a.id === id) || k.current }) : k)
        writer.write([script, "set", key, id])
    }
    function read() { reader.reread() }
    Sh {
        id: reader
        command: [p.script, "--json"]
        onResult: text => {
            let v
            try { v = JSON.parse(text) } catch (e) { return }
            if (writer.busy) return
            p.changing()
            p.kinds = v
            p.loaded()
        }
    }
    // Only its exit code tells a failure: default-apps says why on stderr (sys.exit), which comes in the text, but a change
    // that went well may have news there too (web apps moved to the new browser), which it notifies of itself (#6190)
    Writes {
        id: writer
        name: "default-apps"
        onWritten: (job, text, code) => {
            if (code !== 0) p.failed(text.trim() || "default-apps failed")
            if (!busy) p.read()
        }
    }
}
