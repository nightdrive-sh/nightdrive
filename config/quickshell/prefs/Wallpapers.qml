import QtQuick
import Quickshell
import Quickshell.Io
import qs

// The wallpapers, the user's own (~/Pictures/Wallpapers) and the bundled ones, and the one in use (hypr/scripts/wallpaper)
Scope {
    id: p
    property var list: []                  // [{ path, thumb, name, group, own }]
    property bool loaded: false            // the script makes missing previews the first time, which takes a while
    property string current: ""            // the one in use, its path
    signal done(bool first)

    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/wallpaper"
    function read() { reader.read() }
    function use(path) { reader.changed(); current = path; Quickshell.execDetached([script, "set", path]) }
    // A file picker. The launcher closes for it, and the script opens it at Background after; stay: the window stays, and
    // the list is read again once the pictures are in. In a session of its own, so closing the window doesn't cut a copy
    function add(stay) {
        if (stay) adding.running = true
        else Quickshell.execDetached([script, "add"])
    }
    Process {
        id: adding
        command: ["setsid", "-f", "-w", p.script, "add", "--stay"]
        onExited: p.read()
    }
    function remove(path) {                // one of the user's own, to the trash
        if (current === path) current = ""
        list = list.filter(w => w.path !== path)
        Quickshell.execDetached([script, "remove", path])
        soon.restart()
    }
    Timer { id: soon; interval: 600; onTriggered: p.read() }   // the one in use then (the default, if it was the removed one)

    Reading {
        id: reader
        script: 's="$HOME/.config/hypr/scripts/wallpaper"; "$s" current; "$s" list'
        onFound: text => {
            const lines = text.split("\n").filter(l => l !== "")
            p.current = lines.length ? lines[0] : ""
            p.list = lines.slice(1).map(l => l.split("\t")).filter(f => f.length >= 4)
                .map(f => ({ path: f[0], thumb: f[1], name: f[2], group: f[3], own: f[4] === "1" }))
            const first = !p.loaded
            p.loaded = true
            p.done(first)
        }
    }
}
