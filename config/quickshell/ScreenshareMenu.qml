import QtQuick
import Quickshell

// This screen shared: the top bar's screen-share mark (topbar/scripts/status screenshare) opens it. Who looks now, each
// with its own Stop: another of one's computers through `nightdrive connect` (#5058, config/connect/viewers.py: its
// window there closes and says this computer stopped it), and Companion's Desktop view (#4362, its wayvnc's control
// socket: wayvnc-exit ends it, config/companion/lib/vncshare.py).
Column {
    id: m
    width: parent ? parent.width : 300
    spacing: 10
    signal close()

    readonly property string cmdPath: Quickshell.env("HOME") + "/.local/bin/nightdrive"
    readonly property string companionCtl: Quickshell.env("XDG_RUNTIME_DIR") + "/nightdrive/companion-vnc/control"
    property var viewers: []        // connect viewers --json's: [{ id, viewer, output, window, since }]
    property var companion: null    // Companion's state.json ({ watched, … }) while it shares, else null

    function refresh() { viewersProc.reread(); companionProc.reread() }
    function clock(t) { return Qt.formatTime(new Date(t * 1000), "HH:mm") }
    function stop(id) {
        Quickshell.execDetached([cmdPath, "connect", "stop", id])
        m.viewers = m.viewers.filter(v => v.id !== id)   // at once; the next read confirms
        if (m.viewers.length === 0 && !m.companion) m.close()
    }
    function stopCompanion() {
        Quickshell.execDetached(["wayvncctl", "-S", companionCtl, "wayvnc-exit"])
        m.companion = null
        if (m.viewers.length === 0) m.close()
    }

    Component.onCompleted: refresh()
    Timer { interval: 2000; repeat: true; running: true; onTriggered: m.refresh() }
    Sh {
        id: viewersProc
        command: [m.cmdPath, "connect", "viewers", "--json"]
        onResult: text => {
            let v = []
            try { v = JSON.parse(text).viewers || [] } catch (e) {}
            if (JSON.stringify(v) !== JSON.stringify(m.viewers)) m.viewers = v   // every 2 s: the same rows stay
        }
    }
    Sh {
        id: companionProc
        command: ["sh", "-c", 'cat "$XDG_RUNTIME_DIR/nightdrive/companion-vnc/state.json" 2>/dev/null']
        onResult: text => { try { m.companion = JSON.parse(text) } catch (e) { m.companion = null } }
    }

    MenuHeader { width: parent.width; title: "Screen shared" }

    Column {
        visible: m.viewers.length > 0 || m.companion !== null
        width: parent.width
        spacing: 2
        MenuSection { title: "Looking now"; bottomPadding: 4 }
        Repeater {
            model: m.viewers
            delegate: MenuRow {
                required property var modelData
                width: parent.width
                icon: "monitor"
                label: modelData.viewer
                detail: (modelData.window ? "Desktop in a window" : modelData.output) + "  ·  since " + m.clock(modelData.since)
                checkIcon: "x"
                function navActivate() { m.stop(modelData.id) }
                onClicked: navActivate()
            }
        }
        MenuRow {
            visible: m.companion !== null
            width: parent.width
            icon: "smartphone"
            label: "Companion"
            detail: m.companion && m.companion.watched ? "Desktop view" : "waiting for the app"
            checkIcon: "x"
            function navActivate() { m.stopCompanion() }
            onClicked: navActivate()
        }
    }

    MenuNote {
        visible: m.viewers.length === 0 && m.companion === null
        text: "Nobody is looking at this screen."
    }

    MenuButton {
        visible: m.viewers.length + (m.companion !== null ? 1 : 0) > 1
        width: parent.width
        icon: "screen-share-off"
        label: "Stop all"
        danger: true
        onClicked: { m.viewers.forEach(v => m.stop(v.id)); if (m.companion) m.stopCompanion() }
    }
    MenuNote {
        visible: m.viewers.length + (m.companion !== null ? 1 : 0) > 0
        text: "A click on one stops it."
    }
}
