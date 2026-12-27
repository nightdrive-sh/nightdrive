import QtQuick
import Quickshell
import Quickshell.Io

// The finger beside the lock's password (lock.qml, #6149): runs fingerprint.py, which waits for it, while the lock wants
// one. The password never waits for this: a reader that is gone, hangs or crashes only takes the line under the prompt
// away.
Scope {
    id: finger

    // What the reader is called ("Touch ID", "Fingerprint"); "" when the lock opens with the password alone.
    // hypr/scripts/lock decides (locks.sh: finger_ready)
    readonly property string name: Quickshell.env("NIGHTDRIVE_LOCK_FINGER") || ""
    property bool wanted: false
    readonly property bool listening: name !== "" && wanted
    // The reader waits for a finger now
    property bool ready: false
    // There may be one to wait for: until the reader's side ends a wait without having asked for a finger
    property bool enrolled: name !== ""
    property bool asked: false
    signal matched()
    signal missed(bool last)    // last: too many, the password only until the unlock

    onListeningChanged: if (!listening) ready = false

    Process {
        running: finger.listening
        command: ["python3", "-I", Quickshell.shellDir + "/fingerprint.py"]
        stdout: SplitParser {
            onRead: line => {
                if (!finger.listening) return    // one said as it was being stopped
                finger.ready = line === "wait" || (line === "miss" && finger.ready)
                if (line === "wait") finger.asked = finger.enrolled = true
                else if (line === "off" && !finger.asked) finger.enrolled = false
                if (line === "match") finger.matched()
                else if (line === "miss") finger.missed(false)
                else if (line === "locked") finger.missed(true)
            }
        }
        onExited: finger.ready = false
    }
}
