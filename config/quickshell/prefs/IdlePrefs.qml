import QtQuick
import Quickshell
import qs

// The screensaver: which one, after how long, and when the session locks and the screen turns off (hypr/scripts/idle,
// minutes, 0 = never)
Scope {
    id: p
    property int saver: -1                 // -1 = not read yet
    property int off: -1
    property string style: ""              // random | saver | rain | clock
    signal done()

    readonly property var styles: [["random", "Random", "shuffle"], ["saver", "Synthwave", "sunset"], ["rain", "Rain", "cloud-rain"], ["clock", "Clock", "clock"]]
    readonly property var saverTimes: [2, 5, 10, 15, 20, 30, 60, 0]
    readonly property var offTimes: [5, 10, 15, 20, 30, 45, 60, 0]
    readonly property int lockWithoutOff: 30       // hypr/hypridle.conf: the session locks then with off at never

    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/idle"
    function read() { reader.read() }
    function setSaver(v) { reader.changed(); saver = v; Quickshell.execDetached([script, "saver", String(v)]) }
    function setOff(v) { reader.changed(); off = v; Quickshell.execDetached([script, "off", String(v)]) }
    function setStyle(v) { reader.changed(); style = v; Quickshell.execDetached([script, "style", v]) }
    // The moment lets the launcher close first
    readonly property var previewCommand: ["bash", "-c", "sleep 0.4; \"$HOME/.config/screensaver/start\""]

    Reading {
        id: reader
        script: 's="$HOME/.config/hypr/scripts/idle"; "$s" saver; "$s" off; "$s" style'
        onFound: text => {
            const f = text.trim().split("\n")
            p.saver = parseInt(f[0], 10)
            p.off = parseInt(f[1], 10)
            p.style = f[2] || ""
            p.done()
        }
    }
}
