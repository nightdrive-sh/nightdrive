pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io

// The main screen, for what belongs on one screen and not the focused one: the sessions bar and the notifications
// (#3741). It is the Main display of the Displays window (the "main" line of arrangementFile, arrangement.lua), else
// the one with workspace 1 (where everything comes back to, virtual-display.lua), else the first external one (it has
// 1–9, display.lua), never a virtual one (a tablet over VNC). Workspace 1 alone wasn't enough: empty and not shown,
// Hyprland drops it, and the bar went to the first screen, the laptop's (#3294).
// It follows the file and the screens: unplugged, the Main display gives way to the next in that order, the laptop's
// own screen when it is the only one left.
// While another computer looks at this one (nightdrive connect) on a screen made for its window (HEADLESS-CONNECT-*,
// config/connect/farscreen.py, #5071), that is the main one: whoever looks is the one using the desktop.
Singleton {
    id: ms
    readonly property string arrangementFile: Quickshell.env("HOME") + "/.local/state/nightdrive/arrangement"
    property string mainKey: ""   // "desc:<make model serial>" for an external display, else an output's name

    FileView {
        path: ms.arrangementFile; watchChanges: true; onFileChanged: reload(); printErrors: false
        onLoaded: {
            // The whole arrangement's, before any set: a set's main is only for while the whole one's is missing, and
            // then the fallback below (workspace 1's screen) finds it (#4883)
            const lines = text().split("\n")
            const sets = lines.findIndex(l => l.startsWith("set "))
            const m = (sets < 0 ? lines : lines.slice(0, sets)).map(l => l.match(/^main (.+)$/)).filter(m => m)
            ms.mainKey = m.length ? m[m.length - 1][1].trim() : ""   // the last one wins, as in arrangement.lua
        }
        onLoadFailed: ms.mainKey = ""
    }

    readonly property var screen: {
        const looked = Quickshell.screens.find(s => isLooked(s.name))
        if (looked) return looked
        const real = Quickshell.screens.filter(s => !s.name.startsWith("HEADLESS-"))
        const byName = n => n ? real.find(s => s.name === n) || null : null
        let s = null
        if (mainKey.startsWith("desc:")) {
            // An external display goes by its description, which only Hyprland's monitor object carries
            const mon = Hyprland.monitors.values.find(m => m.lastIpcObject
                                                          && "desc:" + m.lastIpcObject.description === mainKey)
            s = byName(mon ? mon.name : "")
        } else s = byName(mainKey)
        const w1 = Hyprland.workspaces.values.find(w => w.id === 1)
        return s || byName(w1 && w1.monitor ? w1.monitor.name : "")
            || real.find(s => !/^(eDP|LVDS|DSI)-/.test(s.name)) || real[0] || Quickshell.screens[0] || null
    }
    // A screen made for another computer's window: the desk's workspaces come to it, so its bar is a desk screen's
    function isLooked(name) { return name.startsWith("HEADLESS-CONNECT-") }
    readonly property string name: screen ? screen.name : ""
    // The screens someone looks at, for what goes on each (the bar, the drawer): all but a Claude session's test screen,
    // a headless output out of sight that its test windows open on (nightdrive testwin, hypr/test-display.lua)
    readonly property var shown: Quickshell.screens.filter(s => !s.name.startsWith("HEADLESS-AGENT-"))
}
