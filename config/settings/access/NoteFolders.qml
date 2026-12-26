import QtQuick
import Quickshell
import Quickshell.Io

// What Access › Notes' list (the folders Claude uses without asking, #6069) offers to tick: the folders in ~/Notes, those
// inside others too, by their paths there. Read when the panel opens (refresh), as this checkout's `notes folders --json`.
QtObject {
    id: folders
    property var items: []

    function refresh() { if (!reader.running) reader.running = true }

    property Process reader: Process {
        command: [Quickshell.shellDir + "/../../plugins/notes/bin/notes", "folders", "--json"]
        stdout: StdioCollector {
            onStreamFinished: { try { folders.items = JSON.parse(text).folders.map(f => f.path) } catch (e) { folders.items = [] } }
        }
    }
}
