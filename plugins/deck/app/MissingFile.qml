import QtQuick
import Quickshell.Io

// A watched file that may not be there yet (Deck's keys.toml and taste.md, written by its setup with Claude while the
// window is open): a FileView doesn't see a missing file being made, so one that failed to load is tried again every
// few seconds until it is there (#4797). The user's onLoaded and onLoadFailed read it as with a plain FileView.
FileView {
    id: file
    watchChanges: true
    printErrors: false
    onFileChanged: reload()
    onLoaded: retry.stop()
    onLoadFailed: retry.restart()
    property Timer retry: Timer {
        interval: 3000
        // Later than the failure's handler, as in DeckFile: a reload while a failure is being told is dropped
        onTriggered: Qt.callLater(() => file.reload())
    }
}
