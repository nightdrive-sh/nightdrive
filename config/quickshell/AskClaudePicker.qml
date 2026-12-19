import QtQuick
import Quickshell.Io

// The desktop's file picker for Ask Claude's + (zenity, as Mail's Attach): pick() opens it, done() says what came of it,
// the paths picked (none when cancelled or when it didn't run) and its exit code (1: cancelled; anything else but 0:
// it didn't work). AskClaudePanel decides what Ask Claude does meanwhile.
Item {
    id: picker
    readonly property alias running: proc.running
    property int code: -1
    signal done(var paths, int code)

    function pick() {
        if (proc.running) return false
        code = -1
        proc.running = true
        return true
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
