import QtQuick
import Quickshell.Io

// One of Deck's data files, read and watched where Deck keeps it: ~/.local/share/deck, the folder the Hub syncs
// (#3412). A Deck from before kept it in ~/.config/deck or ~/.local/state/deck (oldDir), and moves it when it first
// starts: until then, and on a computer whose Deck isn't updated, the old place is read. The user's onLoaded reads it.
// Missing in both places (a new user's first shelf, curated list, history), it is looked for again every few seconds:
// a FileView doesn't see a missing file being made, so the window would only see it after a restart (#4797).
FileView {
    id: file
    required property string home
    required property string name
    property string oldDir: ".config/deck"
    readonly property string newPath: home + "/.local/share/deck/" + name
    readonly property string oldPath: home + "/" + oldDir + "/" + name
    // The old place was read: a later failure there is Deck moving the file to the new one, so it is followed there.
    // Without this, both places missing would bounce between them for ever
    property bool readOld: false

    path: newPath
    watchChanges: true
    printErrors: false
    onFileChanged: reload()
    onLoaded: readOld = path === oldPath
    // Later, not in the handler: a path changed while its failure is being told drops the next load (Quickshell's
    // "operation finished from dropped operation")
    onLoadFailed: {
        if (path === newPath) {
            Qt.callLater(() => path = oldPath)
        } else if (readOld) {
            readOld = false
            Qt.callLater(() => path = newPath)
        } else {
            retry.restart()
        }
    }
    property Timer retry: Timer {
        interval: 3000
        onTriggered: file.path = file.newPath
    }
}
