import QtQuick
import Quickshell
import Quickshell.Io

// What the window goes back to when it opens again: the photos' size, whether a photo's info shows, and which folders
// are unfolded in the sidebar. This machine's window, not a setting: ~/.local/state, not the shared settings
QtObject {
    id: root
    property int step: -1                   // -1: never chosen
    property bool info: false
    property bool hidden: false             // the sidebar's Hidden unfolded
    property var unfolded: []               // folders
    readonly property string dir: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/nightdrive"
    readonly property FileView file: FileView {
        path: root.dir + "/photos.json"
        blockLoading: true                  // before the first photos are laid out
        blockWrites: true
        atomicWrites: true
        printErrors: false                  // none on a first start
    }
    property bool read: false
    Component.onCompleted: {
        try {
            const d = JSON.parse(file.text())
            if (Number.isInteger(d.step)) step = d.step
            info = d.info === true
            hidden = d.hidden === true
            if (Array.isArray(d.unfolded)) unfolded = d.unfolded.filter(f => typeof f === "string")
        } catch (e) {}
        read = true
    }
    function fold(folder) {
        unfolded = unfolded.includes(folder) ? unfolded.filter(f => f !== folder) : unfolded.concat([folder])
    }
    readonly property string now: JSON.stringify({ step: step, info: info, hidden: hidden, unfolded: unfolded })
    onNowChanged: if (read) saver.restart()
    readonly property Timer saver: Timer { interval: 500; onTriggered: root.save() }
    function save() { if (saver.running || read) { saver.stop(); file.setText(now + "\n") } }
}
