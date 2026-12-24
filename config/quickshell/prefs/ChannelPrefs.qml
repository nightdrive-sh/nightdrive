import QtQuick
import Quickshell
import qs

// The update channel, which is the checkout's branch (`nightdrive channel`): stable | dev | custom, a branch of its own
Scope {
    id: p
    property string channel: ""            // "" = not read yet
    property string branch: ""             // a custom one's
    signal done()
    readonly property var channels: [["stable", "Stable", "shield-check"], ["dev", "Development", "flask-conical"]]
    function read() { reader.reread() }
    // Switches the branch and updates, in a terminal: it says why if it can't (e.g. changes of your own)
    function use(v) {
        Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/terminal", "--class", "floating-tui", "--wait", "--",
                                 "bash", "-c", '"$HOME/.local/bin/nightdrive" channel "$1" --update', "_", v])
    }
    Sh {
        id: reader
        command: [Quickshell.env("HOME") + "/.local/bin/nightdrive", "channel"]
        onResult: text => {
            const m = text.trim().match(/^(\S+)(?: \(branch (.+)\))?/)
            p.channel = m ? m[1] : ""
            p.branch = m && m[2] ? m[2] : ""
            p.done()
        }
    }
}
