import QtQuick
import Quickshell
import qs

// The mouse wheel's scroll speed, a multiplier in a state file that input.lua reads when it loads (input scroll_factor;
// the trackpad has its own)
Scope {
    id: p
    property real scroll: 0                // 0 = not read yet
    signal done()
    readonly property var scrolls: [0.5, 0.75, 1, 1.5, 2, 3]
    readonly property string file: Quickshell.env("HOME") + "/.local/state/nightdrive/mouse-scroll"
    function read() { reader.read() }
    // Saved, then set in the running Hyprland: no reload needed
    function setScroll(v) {
        reader.changed()
        scroll = v
        Quickshell.execDetached(["bash", "-c",
            'mkdir -p "$(dirname "$2")" && printf "%s\\n" "$1" > "$2.tmp" && mv "$2.tmp" "$2" && hyprctl eval "hl.config({ input = { scroll_factor = $1 } })" >/dev/null',
            "_", String(v), file])
    }
    Reading {
        id: reader
        script: 'v=$(cat "$HOME/.local/state/nightdrive/mouse-scroll" 2>/dev/null); echo "${v:-1}"'
        onFound: text => { p.scroll = Number(text.trim()) || 1; p.done() }
    }
}
