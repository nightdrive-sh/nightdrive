import QtQuick
import Quickshell
import Quickshell.Io

// The finger beside the lock's password (lock.qml, #6149): runs fingerprint.py, which waits for it, while the lock wants
// one. The password never waits for this: a reader that is gone, hangs or crashes only takes the icon under the prompt
// away.
Scope {
    id: finger

    // What the reader is called ("Touch ID", "Fingerprint"); "" when the lock opens with the password alone.
    // hypr/scripts/lock decides (locks.sh: finger_ready)
    readonly property string name: Quickshell.env("NIGHTDRIVE_LOCK_FINGER") || ""
    property bool wanted: false
    readonly property bool listening: name !== "" && wanted && !opening
    // The reader waits for a finger now
    property bool ready: false
    signal missed(bool last)    // last: too many, the password only until the unlock
    property int misses: 0      // the wrong fingers so far
    // The right finger: matched at once, opened when the lock is to open, after the time its icon takes to fill
    // (FingerIcon.qml). By a clock, never by the animation's end, and by two of them, the first opens: a QML Timer runs on
    // the animations' clock, which may stand still while the screen is off, and a finger is how it is woken.
    signal matched()
    signal opened()
    // The icon is told this time and is full just before it. Longer would feel slow
    readonly property int openMs: 450
    property bool opening: false
    property bool done: false
    function open() { if (opening && !done) { done = true; opened() } }
    Timer { id: soon; interval: finger.openMs; onTriggered: finger.open() }
    Process { id: soonToo; command: ["sleep", String(finger.openMs / 1000)]; onExited: finger.open() }

    onListeningChanged: if (!listening) ready = false

    Process {
        running: finger.listening
        command: ["python3", "-I", Quickshell.shellDir + "/fingerprint.py", String(Quickshell.processId)]
        stdout: SplitParser {
            onRead: line => {
                if (!finger.listening) return    // one said as it was being stopped
                if (line === "match") {
                    // The clocks first: whatever matched() runs into, the lock opens. Before ready goes, so the icon stays
                    finger.opening = true
                    soon.start(); soonToo.running = true
                    finger.matched()
                    return
                }
                finger.ready = line === "wait" || (line === "miss" && finger.ready)
                if (line === "miss") { finger.misses++; finger.missed(false) }
                else if (line === "locked") finger.missed(true)
            }
        }
        onExited: finger.ready = false
    }
}
