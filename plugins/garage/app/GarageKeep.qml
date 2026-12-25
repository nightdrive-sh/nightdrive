import QtQuick
import Quickshell
import qs.kit

// Where Garage is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the VM picked, the snapshot
// picked in it with the list's scroll and whether the keys are there, and the sidebar as shown. After the user closed
// the window only the VM stays. The VMs are read first; one that is gone leaves the first one. Nothing is asked of a VM.
Scope {
    id: root
    required property var win               // shell.qml's window
    required property var ctl
    required property SnapshotList snapshots
    readonly property bool live: place.live
    property var kept: null

    function close() { place.close() }
    function leave() { place.leave() }
    readonly property string name: win.vm ? win.vm.name : win.picked

    KeepScroll {
        id: scroll
        view: root.snapshots.view
        ids: root.snapshots.snaps.map(s => s.tag)
        of: root.snapshots.vmName
    }
    AppPlace {
        id: place
        name: "garage"
        wait: true
        rest: ({ vm: root.name })
        state: {
            const s = root.snapshots, at = s.snaps[s.current]
            return { vm: root.name, snapshot: at ? at.tag : "", inSnapshots: s.view.focus, scroll: scroll.place,
                     sidebar: root.win.sidebarChoice, list: root.win.listOpen }
        }
        onLoaded: k => {
            if (!k) { place.done(); return }
            root.kept = k
            root.win.picked = k.vm || ""
            root.win.sidebarChoice = typeof k.sidebar === "boolean" ? k.sidebar : null
            root.putBack()
        }
    }
    Connections { target: root.ctl; function onLoadedChanged() { Qt.callLater(root.putBack) } }

    function putBack() {
        const k = kept, s = snapshots
        if (!k || !ctl.loaded) return
        kept = null
        // Another one picked meanwhile, or this one gone: its page as it opens
        if (win.vm && win.vm.name === k.vm) {
            const i = s.snaps.findIndex(x => x.tag === k.snapshot)
            if (i >= 0) s.current = i
            if (k.inSnapshots) s.focusList()
            if (k.list && win.onePane) win.listOpen = true
            scroll.resume(k.scroll)
        }
        place.done()
    }
}
