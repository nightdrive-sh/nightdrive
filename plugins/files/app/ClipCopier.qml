import QtQuick
import Quickshell
import Quickshell.Io
import "Format.js" as Format

// One c / x: lib/clipboard.py with the paths on its stdin, NUL between them (in argv 20 000 passed ARG_MAX and it
// never started, #4722). It exits once it has the clipboard, then serves pastes in the background; done(ok, why) is
// called then, or when it couldn't start. Clip makes it a child of shell.qml, not of the window: a window closed
// right after c would kill it before it took the clipboard, leaving the old one there unsaid.
// A newer copy supersedes it (stop()): it is killed if it hasn't taken the clipboard yet, and done isn't called, so
// a slow cut of thousands can't take the clipboard after a quick copy that came later.
Process {
    id: c
    property var paths: []
    property bool isCut: false
    property var done: null              // (ok, why)
    property var after: []               // what waits for the clipboard (a paste): run once this is over
    property bool began: false
    property bool superseded: false
    signal over()

    function stop() { superseded = true; if (running) signal(15) }
    function finish(ok, why) {
        if (!superseded && done) done(ok, why)
        const a = after
        after = []
        over()
        for (const f of a) f()
        destroy()
    }

    running: true
    command: ["python3", Quickshell.shellDir + "/../lib/clipboard.py", isCut ? "cut" : "copy", "--paths-from", "-"]
    stdinEnabled: true
    stderr: StdioCollector { id: err }
    onStarted: { began = true; write(paths.map(Format.wire).join("\0")); stdinEnabled = false }   // bytes kept (#4721)
    onExited: code => finish(code === 0, err.text.trim().split("\n").pop() || "the clipboard couldn't be taken")
    // Never started: running goes false with no started before it, and no exited after
    onRunningChanged: if (!running && !began) finish(false, "Files couldn't start its clipboard helper")
}
