pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Tells when something is mounted or unmounted (a stick, a network drive), so the sidebar's places are read again
// (Places): one findmnt for all of Files' windows, which sleeps until the kernel says so, and ends with
// Files however that ends (setpriv).
Singleton {
    id: root
    signal changed()

    Process {
        id: poll
        running: true
        command: ["setpriv", "--pdeathsig", "TERM", "findmnt", "--poll", "--noheadings", "--output", "ACTION"]
        stdout: SplitParser { onRead: settle.start() }
        onExited: again.start()           // it never ends by itself
    }
    // A stick's or a drive's mounts come several at once: one read for them, and at most one a second
    Timer { id: settle; interval: 1000; onTriggered: root.changed() }
    Timer { id: again; interval: 10000; onTriggered: { poll.running = true; root.changed() } }
}
