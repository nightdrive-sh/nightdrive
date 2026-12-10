import QtQuick
import Quickshell
import Quickshell.Io

// One area of Nightdrive's shared settings (#3358, docs/sync.md): ~/.config/nightdrive/settings/<area>.json, the file
// hypr/scripts/ndsettings.py reads and writes for the shell scripts and Python. Watched, so a change from either side
// shows at once.
//   NdSettings { id: bar; area: "bar" }    bar.values.hidden    bar.set({ hidden: [...] })   (null unsets a key)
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
    property var values: ({})
    readonly property string file: Quickshell.env("HOME") + "/.config/nightdrive/settings/" + area + ".json"
    readonly property string tool: Quickshell.env("HOME") + "/.config/hypr/scripts/ndsettings.py"
    property bool migrated: false    // migrate() started
    property bool moved: false       // and done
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

    function set(changes) {
        view.reload()
        view.waitForJob()
        const text = view.text()
        const v = parse(text)
        if (!text && !moved) {
            // Shown at once, written once the migration is done (mig's onExited sets it again over what that brought)
            pending = Object.assign({}, pending || {}, changes)
            const shown = Object.assign({}, values, changes)
            for (const k in changes) if (changes[k] === null || changes[k] === undefined) delete shown[k]
            values = shown
            migrate()
            return
        }
        for (const k in changes) {
            if (changes[k] === null || changes[k] === undefined) delete v[k]
            else v[k] = changes[k]
        }
        values = v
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
        // Only a real change: the same values again would rebuild what depends on them (the launcher's list, its selection)
        onLoaded: {
            const v = s.parse(text())
            if (JSON.stringify(v) !== JSON.stringify(s.values)) s.values = v
        }
        onLoadFailed: {
            if (Object.keys(s.values).length) s.values = ({})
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
}
