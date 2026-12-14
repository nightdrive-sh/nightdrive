import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io

// The clipboard shared with a VM by its window's focus, as UTM and Parallels share theirs: the host's into it as its
// window gets the keyboard (#3117: copy on the host, click the VM, paste there), and its own back as the window loses it
// (#3442: copy in the VM, click another window, paste there). garage-ctl clip-auto and clip-back (lib/clip.sh) do the
// rest, quietly: only a VM whose setting allows it (on unless turned off in its Settings), only text, not a password
// manager's, and only what has changed since the two were last the same. The text never passes through here.
Item {
    id: root

    readonly property string ctl: Quickshell.shellDir + "/../bin/garage-ctl"
    readonly property int retryMs: 300      // a window's details not in yet: Hyprland's list is refreshed meanwhile
    property int retries: 0
    property int vm: 0                      // the pid of the VM whose window has the keyboard, 0 for none
    // The calls still to come, in order: from one VM to another, the first one's text must be here before it goes on to
    // the second
    property var queue: []

    function focused() {
        const t = Hyprland.activeToplevel
        const o = t && t.lastIpcObject
        if (!t) return
        if (!o || !o.class) {
            // Just opened: its class and pid come with the next refresh
            if (retries++ < 5) { Hyprland.refreshToplevels(); retry.restart() }
            return
        }
        retries = 0
        if (!o.class.startsWith("qemu-system-") || !o.pid || o.pid === vm) return
        vm = o.pid
        call("clip-auto", vm)
    }

    function unfocused() {
        if (!vm) return
        call("clip-back", vm)
        vm = 0
    }

    // The same call still waiting goes now instead: clicking to and fro mustn't pile them up
    function call(what, pid) {
        queue = queue.filter(c => c.what !== what || c.pid !== pid).concat([{ what: what, pid: pid }])
        next()
    }

    function next() {
        if (proc.running || !queue.length) return
        const c = queue[0]
        queue = queue.slice(1)
        proc.command = [ctl, c.what, String(c.pid)]
        proc.running = true
    }

    Connections {
        target: Hyprland
        function onActiveToplevelChanged() { root.unfocused(); root.retries = 0; root.focused() }
        // On an empty workspace no window has the keyboard, but activeToplevel stays the last one, and doesn't change on
        // coming back to it either: Hyprland's own event says both, with the window's address or none
        function onRawEvent(event) {
            if (event.name !== "activewindowv2") return
            const t = Hyprland.activeToplevel
            if (event.data === "") root.unfocused()
            else if (!root.vm && t && t.address === event.data) root.focused()
        }
    }
    Timer { id: retry; interval: root.retryMs; onTriggered: root.focused() }

    Process {
        id: proc
        onExited: root.next()
    }
}
