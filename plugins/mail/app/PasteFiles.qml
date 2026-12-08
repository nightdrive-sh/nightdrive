import QtQuick
import Quickshell
import Quickshell.Io

// A paste in the message being written (#3304): files on the clipboard (Files' ⌘C / y, another file browser's copy)
// are attached, as `nightmail new FILE…` and a drop attach them; anything else pastes as text, as before. The clipboard
// is asked first (lib/clipfiles.py), so the key is taken from the field and the text pasted into it afterwards: the
// same field, where the caret was. Apart from Compose.qml, which hands each of its fields' keys here.
QtObject {
    id: root
    required property var composer          // Compose.qml: attach(), status, failed

    property var target: null               // the field the paste goes into, should it be text
    property int message: 0                 // the message it was asked for: another may be open once it is read
    readonly property Process reader: Process {
        command: ["python3", Quickshell.shellDir + "/../lib/clipfiles.py"]
        stdout: StdioCollector { onStreamFinished: root.read(text) }
    }

    // ⌘V comes as Shift+Insert (Hyprland's bindings.lua); Ctrl+V and the platform's Paste too
    function isPaste(e) {
        return e.matches(StandardKey.Paste) || (e.key === Qt.Key_Insert && e.modifiers & Qt.ShiftModifier)
            || (e.key === Qt.Key_V && (e.modifiers & Qt.ControlModifier) && !(e.modifiers & Qt.ShiftModifier))
    }
    // For a field's Keys.onPressed: true (and the key taken) when it was a paste
    function key(e, field) {
        if (!isPaste(e)) return false
        e.accepted = true
        if (reader.running) return true
        target = field; message = composer.message
        reader.running = true
        return true
    }
    // A drop on the window: its uri-list
    readonly property Component dropper: Component {
        Process {
            id: d
            property string uris
            property int message
            command: ["python3", Quickshell.shellDir + "/../lib/clipfiles.py", "drop"]
            running: true
            stdinEnabled: true
            onStarted: { write(uris); stdinEnabled = false }
            stdout: StdioCollector { onStreamFinished: { if (d.message === root.composer.message) root.dropped(text); d.destroy() } }
        }
    }
    function drop(uris) { dropper.createObject(root, { uris: uris, message: composer.message }) }
    function dropped(text) {
        let r = null
        try { r = JSON.parse(text) } catch (err) { r = { files: [], folders: [], others: 1 } }
        if (r.others) {
            composer.failed = true
            composer.status = r.others === 1 ? "Not attached: not a file on this computer that can be read"
                            : r.others + " not attached: not files on this computer that can be read"
        }
        take(r.files, r.folders)
    }
    function read(text) {
        if (message !== composer.message) return
        let r = null
        try { r = JSON.parse(text) } catch (err) {}
        const files = r ? r.files : [], folders = r ? r.folders : []
        if (!files.length && !folders.length) { if (target) target.paste(); return }
        take(files, folders)
    }
    function take(files, folders) {
        if (files.length) composer.attach(files)
        if (folders.length) {
            composer.failed = true
            composer.status = folders.length === 1 ? "A folder isn't attached: compress it first (c in Files)"
                            : folders.length + " folders aren't attached: compress them first (c in Files)"
        }
    }
}
