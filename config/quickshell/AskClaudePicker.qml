import QtQuick
import Quickshell.Io

// The desktop's file picker for Ask Claude's + (zenity, as Mail's Attach). Ask Claude steps out of sight meanwhile
// (picking: AskClaudeToast hides and lets go of the keyboard, which it holds over every window), and comes back as it
// was, the offer, the words written and the conversation with it, the files picked beside the + (review, #5486: closing
// it lost the offer, and its reopen() could start a new conversation). Closed meanwhile (Hyper Space), the files open
// it again, as the bottom bar's button's drop does. A picker that didn't run brings it back with the error sound.
// A window of its own stays: the picker comes over it.
Item {
    id: picker
    required property var panel           // AskClaudePanel: its windowed, open, session and what it does with files
    readonly property alias running: proc.running
    property bool picking: false
    property int code: -1

    function pick() {
        if (proc.running) return
        if (!panel.windowed) picking = true
        code = -1
        proc.running = true
    }
    // What came of it: the paths picked (none when cancelled or when it didn't run) and its exit code (1: cancelled;
    // anything else but 0: it didn't work)
    function done(paths, code) {
        picking = false
        if (!paths.length) {
            if (code !== 0 && code !== 1) panel.refuse()
            if (panel.open) panel.takeKeys()
            return
        }
        if (panel.open) panel.dropFiles(paths)
        else panel.session.filesDropped(paths)
    }
    Process {
        id: proc
        command: ["zenity", "--file-selection", "--multiple", "--separator=\n", "--title=Attach files"]
        stdout: StdioCollector { id: out }
        onExited: code => picker.code = code
        // Not onExited alone: a program that can't start never exits. Later, so its output is all read
        onRunningChanged: if (!running) Qt.callLater(() => picker.done(out.text.split("\n").filter(f => f.startsWith("/")), picker.code))
    }
}
