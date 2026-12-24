import Quickshell
import qs

// Which app Hyper (Caps Lock) + a letter or digit opens: yours over the defaults (Nightdrive's, the plugins', your
// config's). hypr/scripts/app-keys has the choices. Only these keys: the others stay in the config files.
Scope {
    id: p
    property var info: null                 // app-keys --json: { keys: [{ key, set, default, app }], free, apps }, null until read
    property bool busy: false               // from a change until the keys are read again: what shows is from before it
    property bool wrote: false              // … and only the reading after it ends that
    signal changing()                       // the keys are about to change
    signal loaded()
    signal written(var job, string error)   // error "": it went well
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/app-keys"

    function find(key) { return ((info || {}).keys || []).find(k => k.key === key) || null }
    // The id of the app a key opens now, its default's too: "" when it opens none, or one app-keys only knows the name of
    function opens(k) { return k.app ? k.app.id : !k.set && k.default.app ? k.default.app : "" }
    // … and what to call it
    function appName(k) { return k.app ? k.app.name : k.set ? "No app" : k.default.name }
    function appIcon(k) { return k.app ? k.app.icon : !k.set && k.default.icon || "" }
    // An app app-keys only knows by name can't move
    function movable(k) { return opens(k) !== "" }
    // The apps for a key: those another one already opens are left out, as their key is changed on their own row. mine: the
    // app the key has, which stays among them
    function appsFor(mine) {
        if (!info) return []
        const taken = info.keys.map(opens).filter(id => id !== "" && id !== mine)
        return info.apps.filter(a => taken.indexOf(a.id) < 0)
    }
    // [{ key, was }]: was, the default a free key had, left without an app
    readonly property var free: !info ? [] : info.free.map(f => {
        const k = find(f)
        return { key: f, was: k && k.default ? k.default.name : "" }
    })

    // One change at a time: a second built from what shows before the first is read back acts on a key that moved. false: not now
    function change(args, job) {
        if (busy) return false
        busy = true
        writer.write([script].concat(args), job)
        return true
    }
    function use(key, app, job) { return change(["set", key, app], job) }
    function move(key, to, job) { return change(["move", key, to], job) }
    function reset(key, job) { return change(["set", key, "default"], job) }
    // A key with no default just goes
    function clear(key, job) { const k = find(key); return change(["set", key, k && k.default ? "none" : "default"], job) }

    function read() { reader.reread() }
    Sh {
        id: reader
        command: [p.script, "--json"]
        onResult: text => {
            let v = null
            try { v = JSON.parse(text) } catch (e) {}
            if (writer.busy) return
            if (v) { p.changing(); p.info = v }
            if (p.wrote) { p.wrote = false; p.busy = false }
            if (v) p.loaded()
        }
    }
    Writes {
        id: writer
        name: "app-keys"
        onWritten: (job, text, code) => {
            p.written(job, code !== 0 || text.trim() !== "" ? text.trim() || "app-keys failed" : "")
            p.wrote = true
            p.read()
        }
    }
}
