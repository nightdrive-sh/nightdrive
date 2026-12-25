import QtQuick
import Quickshell
import Quickshell.Io

// One area of Nightdrive's shared settings (#3358, docs/sync.md): ~/.config/nightdrive/settings/<area>.json, the file
// hypr/scripts/ndsettings.py reads and writes for the shell scripts and Python. Watched, so a change from either side
// shows at once.
//   NdSettings { id: bar; area: "bar" }    bar.values.hidden    bar.set({ hidden: [...] })   (null unsets a key)
// values are this machine's (#3360): its own file, machines/<machine>/<area>.json (`ndsettings.py path AREA --here`),
// over the shared one key by key, a null there taking the key away. set() writes a key that file has there, the rest to
// the shared file, as ndsettings.py's update() does.
// set() writes in-process and in order, as a process per save could land out of order (#4762), the same text as
// ndsettings.py (canonical below), and keeps the other keys as the file has them at that moment: it reads the file again
// first, so a script's key written just before isn't lost. It can't take ndsettings.py's lock, so a script writing in the
// same few milliseconds can still lose to it, or it to the script. A key not set is missing from values: the reader
// keeps its own default.
// When the file isn't there, `ndsettings.py migrate AREA` runs once: it moves the area's files from before in (an
// install that hasn't run `nightdrive update` since) and makes the folder, which FileView can't. A set() meanwhile waits
// for it: written first, its keys would be newer than the old files' and win over them (a hidden list built from none).
Scope {
    id: s
    required property string area
    property var values: ({})        // this machine's: shared, with here over it
    property var shared: ({})        // the shared file's
    property var here: ({})          // this machine's own file's
    readonly property string file: Quickshell.env("HOME") + "/.config/nightdrive/settings/" + area + ".json"
    readonly property string tool: Quickshell.env("HOME") + "/.config/hypr/scripts/ndsettings.py"
    property string hereFile: ""     // from ndsettings.py (the machine's name is sync's, or the hostname)
    property bool hereExists: false
    property bool migrated: false    // migrate() started
    property bool moved: false       // and done
    readonly property bool known: read || moved      // values are what the disk has, not only empty as it isn't read yet
    property bool read: false
    property var pending: null       // the changes of a write that failed for the missing folder, set again once it is made

    function parse(t) {
        try {
            const v = JSON.parse(t)
            return v && typeof v === "object" && !Array.isArray(v) ? v : {}
        } catch (e) { return {} }
    }
    // Keys sorted at every depth, two-space indent, a newline at the end: json.dumps(sort_keys=True, indent=2)'s text
    function sorted(v) {
        if (Array.isArray(v)) return v.map(sorted)
        if (v === null || typeof v !== "object") return v
        const out = {}
        for (const k of Object.keys(v).sort()) out[k] = sorted(v[k])
        return out
    }
    function canonical(v) { return JSON.stringify(sorted(v), null, 2) + "\n" }
    // Only a real change: the same values again would rebuild what depends on them (the launcher's list, its selection)
    function combine() {
        const v = Object.assign({}, shared)
        for (const k in here) {
            if (here[k] === null) delete v[k]
            else v[k] = here[k]
        }
        if (JSON.stringify(v) !== JSON.stringify(values)) values = v
    }

    function set(changes) {
        if (hereExists) {
            hereView.reload()
            hereView.waitForJob()
            const h = parse(hereView.text())
            const rest = {}
            let mine = false
            for (const k in changes) {
                if (k in h) { h[k] = changes[k] === undefined ? null : changes[k]; mine = true }
                else rest[k] = changes[k]
            }
            if (mine) {
                here = h
                hereView.setText(canonical(h))
            }
            changes = rest
            if (!Object.keys(changes).length) { combine(); return }
        }
        view.reload()
        view.waitForJob()
        const text = view.text()
        const v = parse(text)
        if (!text && !moved) {
            // Shown at once, written once the migration is done (mig's onExited sets it again over what that brought)
            pending = Object.assign({}, pending || {}, changes)
            const shown = Object.assign({}, shared, changes)
            for (const k in changes) if (changes[k] === null || changes[k] === undefined) delete shown[k]
            shared = shown
            combine()
            migrate()
            return
        }
        for (const k in changes) {
            if (changes[k] === null || changes[k] === undefined) delete v[k]
            else v[k] = changes[k]
        }
        shared = v
        combine()
        pending = Object.assign({}, pending || {}, changes)
        view.setText(canonical(v))
    }
    function migrate() {
        if (migrated) return
        migrated = true
        mig.running = true
    }

    FileView {
        id: view
        path: s.file; watchChanges: true; onFileChanged: reload(); printErrors: false
        atomicWrites: true
        onLoaded: { s.shared = s.parse(text()); s.combine(); s.read = true }
        onLoadFailed: {
            s.shared = ({})
            s.combine()
            s.migrate()
        }
        onSaved: s.pending = null
        onSaveFailed: s.migrate()
    }
    Process {
        id: mig
        command: ["python3", "-I", s.tool, "migrate", s.area]
        // The path set again: a file that wasn't there when the watch began isn't watched until then. A failed write is
        // set again over what the migration brought, not written as it was, which would drop those keys
        onExited: {
            s.moved = true
            view.path = ""
            view.path = s.file
            const p = s.pending
            s.pending = null
            if (p) s.set(p)
        }
    }

    // This machine's own values. Their folder is named for sync's name for the machine, or its hostname before it
    // joined: asked again when sync's name comes or changes (a join moves the folder)
    Process {
        id: where
        running: true
        command: ["python3", "-I", s.tool, "path", s.area, "--here"]
        stdout: StdioCollector { onStreamFinished: s.hereFile = text.trim() }
    }
    readonly property string machineFile: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state")
                                          + "/nightdrive/sync/machine"
    property string machine: ""
    property bool machineRead: false
    // The folder hereFile names (machines/<name>/<area>.json) isn't sync's name: asked again
    function checkHere() {
        if (machine && hereFile && hereFile.split("/").slice(-2)[0] !== machine && !where.running) where.running = true
    }
    onHereFileChanged: checkHere()
    FileView {
        id: machineView
        path: s.machineFile; watchChanges: true; onFileChanged: reload(); printErrors: false
        onLoaded: { s.machineRead = true; s.machine = text().trim(); s.checkHere() }
        onLoadFailed: s.machineRead = false
    }
    FileView {
        id: hereView
        path: s.hereFile; watchChanges: true; onFileChanged: reload(); printErrors: false
        atomicWrites: true
        onLoaded: { s.hereExists = true; s.here = s.parse(text()); s.combine() }
        onLoadFailed: { s.hereExists = false; s.here = ({}); s.combine() }
    }
    // A file made after the watch began isn't watched (`ndsettings.py override` makes it, `sync join` sync's name):
    // looked for again until it is
    Timer {
        interval: 3000; repeat: true; running: s.hereFile !== "" && (!s.hereExists || !s.machineRead)
        onTriggered: {
            if (!s.hereExists) { hereView.path = ""; hereView.path = s.hereFile }
            if (!s.machineRead) { machineView.path = ""; machineView.path = s.machineFile }
        }
    }
}
