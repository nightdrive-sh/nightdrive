import QtQuick
import Quickshell
import Quickshell.Io

// Which kinds of Home Assistant's devices the launcher shows (rooms, search, counts); pinned ones show anyway.
// ~/.local/state/nightdrive/home.json { hidden: [domains] }, watched; no file = automations and buttons hidden (maintenance
// buttons like Restart / Identify, and automations are logic, not things to press)
Scope {
    id: p
    readonly property var defaultHidden: ["automation", "button", "input_button"]
    property var hidden: defaultHidden
    signal changing()                       // just before it does
    // In the launcher's section order; Buttons covers both button domains
    readonly property var kinds: [["Lights", ["light"]], ["Switches", ["switch"]], ["Fans", ["fan"]], ["Covers", ["cover"]],
                                  ["Climate", ["climate"]], ["Media", ["media_player"]], ["Locks", ["lock"]], ["Helpers", ["input_boolean"]],
                                  ["Scenes", ["scene"]], ["Scripts", ["script"]], ["Automations", ["automation"]], ["Buttons", ["button", "input_button"]]]
    readonly property string file: Quickshell.env("HOME") + "/.local/state/nightdrive/home.json"
    function set(domains, off) {
        const n = hidden.filter(d => domains.indexOf(d) < 0).concat(off ? domains : [])
        changing()
        hidden = n
        Quickshell.execDetached(["bash", "-c", 'mkdir -p "$(dirname "$2")" && printf "%s\\n" "$1" > "$2.tmp" && mv "$2.tmp" "$2"',
                                 "_", JSON.stringify({ hidden: n }), file])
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
            const n = Array.isArray(v.hidden) ? v.hidden : p.defaultHidden
            if (JSON.stringify(n) !== JSON.stringify(p.hidden)) { p.changing(); p.hidden = n }
        }
        onLoadFailed: p.found = false
    }
}
