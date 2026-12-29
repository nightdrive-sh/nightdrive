import QtQuick
import Quickshell
import Quickshell.Io

// Files' settings (⌘,), ~/.config/nightdrive/files/settings.json: one of these in Files (shell.qml) for all its windows
// and one in each Open or Save window (picker.qml), a process of its own. Each follows the others' changes, and set()
// reads the file again first, so a change made in one process keeps what another has just written (#6266).
Item {
    id: root
    readonly property var defaults: ({ layout: "normal", trashAsk: "keys" })
    property var values: defaults
    readonly property string dir: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/nightdrive/files"

    // What the file has over the defaults; none yet, or one that can't be read: as they were
    function read() { try { values = Object.assign({}, defaults, JSON.parse(file.text())) } catch (e) {} }
    function set(key, value) {
        file.reload()
        file.waitForJob()
        read()
        const v = Object.assign({}, values)
        v[key] = value
        values = v
        file.setText(JSON.stringify(v, null, 2) + "\n")
    }

    FileView {
        id: file
        path: root.dir + "/settings.json"
        blockLoading: true
        blockWrites: true                 // an Open window may quit right after, and the next set() reads it back
        atomicWrites: true                // the other processes never read half of it
        watchChanges: true
        printErrors: false                // none yet: the defaults
        onFileChanged: reload()
        onLoaded: root.read()
    }
    // The folder made before the first write could need it (FileView doesn't make it)
    Component.onCompleted: Quickshell.execDetached(["mkdir", "-p", dir])
}
