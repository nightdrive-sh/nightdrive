import QtQuick
import Quickshell
import qs
import qs.kit

// The top bar's look: its opacity, its icons' colour and opacity, the highlight (hypr/scripts/bar-style) and the clock's
// date format (topbar/scripts/clock style). Read by read(), as other hands change it too; read() says so once done.
// The parts of prefs/ are the settings' state and writing, one copy for the launcher's levels and the Settings window's
// pages (#5722): both show what these hold and change it through them, each in rows of its own.
Scope {
    id: p
    property int opacity: -1               // %, -1 = not read yet
    property string icons: ""              // light | dark
    property int iconOpacity: -1
    property string highlight: ""          // theme | white | black
    property string date: ""               // auto | dmy | mdy | iso
    signal done()

    readonly property var iconColors: [["light", "White"], ["dark", "Black"]]
    readonly property var highlights: [["theme", "Theme color"], ["white", "White"], ["black", "Black"]]
    // auto is the region's day (Settings › Region, the kit's Regional); topbar/scripts/clock writes the same
    readonly property var dates: [["auto", "As the region", ""], ["dmy", "Day first", "d.M."], ["mdy", "Month first", "M/d"],
                                  ["iso", "ISO", "MM-dd"]]
    // Today's date in one of them
    function sample(pattern) { return Regional.format(new Date(), pattern || "day") }

    readonly property string style: Quickshell.env("HOME") + "/.config/hypr/scripts/bar-style"
    readonly property string clock: Quickshell.env("HOME") + "/.config/topbar/scripts/clock"
    function read() { reader.read() }
    function setOpacity(v) { reader.changed(); opacity = v; Quickshell.execDetached([style, "opacity", String(v)]) }
    function setIcons(v) { reader.changed(); icons = v; Quickshell.execDetached([style, "icons", v]) }
    function setIconOpacity(v) { reader.changed(); iconOpacity = v; Quickshell.execDetached([style, "icon-opacity", String(v)]) }
    function setHighlight(v) { reader.changed(); highlight = v; Quickshell.execDetached([style, "highlight", v]) }
    function setDate(v) { reader.changed(); date = v; Quickshell.execDetached([clock, "style", v]) }     // the clock refreshes the bar itself

    Reading {
        id: reader
        // show: the four from one read of the settings, not four (each getter would start Python)
        script: '~/.config/hypr/scripts/bar-style show | jq -r ".opacity, .icons, .icon_opacity, .highlight"; ~/.config/topbar/scripts/clock style'
        onFound: text => {
            const f = text.trim().split("\n")
            p.opacity = parseInt(f[0], 10)
            p.icons = f[1] || ""
            p.iconOpacity = parseInt(f[2], 10)
            p.highlight = f[3] || ""
            p.date = f[4] || ""
            p.done()
        }
    }
}
