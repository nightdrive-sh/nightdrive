import QtQuick
import Quickshell.Io

// The records of the changes under way (lib/jobs.py, `cli.py jobs`), for every window of this Files: a copy goes on when the
// window that began it closes or Files loads again, and any window shows it (Ops, OpKept). Followed only while there are
// some: looked for as Files starts, as a window opens or closes, and when a change has a row and there are more windows.
Item {
    id: root
    required property string helper
    property var records: []              // those under way
    signal ended(var record)              // one over that nobody was told of: now a window is
    property bool again: false            // asked for while it was at its end

    function look() { if (follower.running) again = true; else follower.running = true }
    // With no window open (Files still takes the clipboard) nobody would hear an end it takes: it stays for the next one
    function stop() { again = false; follower.running = false }
    Process {
        id: follower
        command: ["python3", root.helper, "jobs"]
        stdout: SplitParser {
            onRead: line => {
                let d
                try { d = JSON.parse(line) } catch (e) { return }
                if (d.jobs) root.records = d.jobs
                for (const r of d.ended || []) root.ended(r)
            }
        }
        onExited: { root.records = []; if (root.again) { root.again = false; Qt.callLater(root.look) } }
    }
}
