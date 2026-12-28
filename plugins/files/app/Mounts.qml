pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Tells when something is mounted or unmounted (a stick, a network drive), so the sidebar's places are read again
// (Places): one findmnt for all of Files' windows, which sleeps until the kernel says so, and ends with
// Files however that ends (setpriv). It also knows where the network drives are (driveOf), from the kernel's own list:
// asking the folder itself is the call that waits when a drive doesn't answer (#6171).
Singleton {
    id: root
    signal changed()
    // The mount points whose every call may wait for a server or another program: FUSE's (rclone's, sshfs's, GVfs's;
    // not the document portal's) and the kernel's network ones
    property var drives: []
    readonly property var remote: /^(fuse\.(?!portal$).+|nfs4?|cifs|smb3|smbfs|9p|davfs|ceph|afs|autofs)$/
    // The drive's mount point when reading the folder path asks one: a folder on it, or the one the mount point is in,
    // whose listing asks the mount point too; "" for any other
    function driveOf(path) {
        const p = path.replace(/\/+$/, "") || "/"
        for (const l in links) if (p === l || p.startsWith(l + "/")) return links[l]
        return drives.find(d => p === d || p.startsWith(d + "/")) || drives.find(d => d.slice(0, d.lastIndexOf("/")) === (p === "/" ? "" : p)) || ""
    }
    // The disk the folder path is on, as the kernel's list has it: another text once something else is mounted there
    property var points: ({})             // mount point → what is mounted on it
    function diskOf(path) {
        for (let p = path; p; p = p === "/" ? "" : p.slice(0, p.lastIndexOf("/")) || "/") if (points[p]) return points[p]
        return ""
    }
    // Folders that are on a drive through a link, which only a look at the disk tells: listing.py says so of each as it is
    // first opened, and from then on it is read as the drive's others are
    property var links: ({})              // path → mount point
    function linked(path, drive) { links = Object.assign({}, links, { [path.replace(/\/+$/, "")]: drive }) }
    function look() {
        const out = [], on = {}
        for (const line of table.text().split("\n")) {
            const f = line.split(" ")
            if (f.length < 3) continue
            const point = f[1].replace(/\\([0-7]{3})/g, (m, o) => String.fromCharCode(parseInt(o, 8)))
            on[point] = f.slice(0, 3).join(" ")
            if (remote.test(f[2])) out.push(point)
        }
        out.sort()
        if (JSON.stringify(out) !== JSON.stringify(drives)) {
            // Another drive's coming or going leaves what is known of the others' links
            const kept = {}
            for (const l in links) if (out.indexOf(links[l]) >= 0) kept[l] = links[l]
            links = kept
            drives = out
        }
        points = on
    }
    readonly property FileView table: FileView {
        path: "/proc/self/mounts"
        blockAllReads: true                // the kernel's own memory: there before the first folder is asked for
        printErrors: false
        onLoaded: root.look()
    }
    Component.onCompleted: look()

    Process {
        id: poll
        running: true
        command: ["setpriv", "--pdeathsig", "TERM", "findmnt", "--poll", "--noheadings", "--output", "ACTION"]
        stdout: SplitParser { onRead: { root.table.reload(); settle.start() } }
        onExited: again.start()           // it never ends by itself
    }
    // A stick's or a drive's mounts come several at once: one read for them, and at most one a second
    Timer { id: settle; interval: 1000; onTriggered: root.changed() }
    Timer { id: again; interval: 10000; onTriggered: { poll.running = true; root.table.reload(); root.changed() } }
}
