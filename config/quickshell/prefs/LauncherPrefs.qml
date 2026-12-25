import QtQuick
import Quickshell
import Quickshell.Io

// The launcher's own settings: { fuzzy, shortcuts, deck, comma, contacts, notes, calendar, maps } in
// ~/.local/state/nightdrive/launcher.json, watched, so the launcher and the Settings window follow each other.
// Missing = on; deck (the music player's albums and artists in the search), comma (the calculator's decimal comma) and
// calendar (the next events) only when asked for: events rarely are what one searches the launcher for (#5313).
Scope {
    id: p
    property var values: ({ fuzzy: true, shortcuts: true, deck: false, comma: false, contacts: true, notes: true, calendar: false, maps: true })
    readonly property string file: Quickshell.env("HOME") + "/.local/state/nightdrive/launcher.json"
    function set(key, on) {
        const n = Object.assign({}, values); n[key] = on
        values = n
        Quickshell.execDetached(["bash", "-c", 'mkdir -p "$(dirname "$2")" && printf "%s\\n" "$1" > "$2.tmp" && mv "$2.tmp" "$2"',
                                 "_", JSON.stringify(n), file])
        look.restart()
    }
    // A file that wasn't there when the watch began isn't watched: the path set again looks for it anew
    property bool found: false
    function read() { if (found) view.reload(); else { view.path = ""; view.path = file } }
    Timer { id: look; interval: 500; onTriggered: if (!p.found) p.read() }
    FileView {
        id: view
        path: p.file; watchChanges: true; onFileChanged: reload(); printErrors: false
        onLoaded: {
            p.found = true
            let v = {}
            try { v = JSON.parse(text()) || {} } catch (e) {}
            const n = { fuzzy: v.fuzzy !== false, shortcuts: v.shortcuts !== false, deck: v.deck === true, comma: v.comma === true, contacts: v.contacts !== false, notes: v.notes !== false, calendar: v.calendar === true, maps: v.maps !== false }
            if (JSON.stringify(n) !== JSON.stringify(p.values)) p.values = n
        }
        onLoadFailed: p.found = false
    }
}
