import QtQuick
import Quickshell

// Screens shared, both ways (#5826): the top bar's screen-share mark (topbar/scripts/status screenshare) opens it.
// Viewing: other computers' screens open in a window here (ConnectScreens): a click brings the window forward, ✕ closes
// it. Sharing this screen: who looks now, each with its own Stop: another of one's computers through `nightdrive connect` (#5058, config/connect/viewers.py: its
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
    readonly property var viewing: ConnectScreens.viewing
    readonly property int sharing: viewers.length + (companion !== null ? 1 : 0)
    property bool closed: false     // one was closed from here: with the last thing listed gone the menu goes too

    function refresh() { viewersProc.reread(); companionProc.reread(); ConnectScreens.readViewing() }
    // Which screen only when it is one of the computer's own: a window's own screen, the usual, would only cut the name
    // No time: a session begun before an update that writes it down
    function since(output, t) { return [output, t ? "since " + Qt.formatTime(new Date(t * 1000), "HH:mm") : ""].filter(s => s).join("  ·  ") }
    function stop(id) {
        Quickshell.execDetached([cmdPath, "connect", "stop", id])
        m.viewers = m.viewers.filter(v => v.id !== id)   // at once; the next read confirms
        if (m.sharing + m.viewing.length === 0) m.close()
    }
    function stopCompanion() {
        Quickshell.execDetached(["wayvncctl", "-S", companionCtl, "wayvnc-exit"])
        m.companion = null
        if (m.sharing + m.viewing.length === 0) m.close()
    }
    // Forward after the menu, which holds the keyboard, has gone
    function show(name) { m.close(); ConnectScreens.show(name) }
    function closeScreen(name) { m.closed = true; ConnectScreens.close(name) }
    onViewingChanged: if (closed && sharing + viewing.length === 0) m.close()

    // The list outlives the menu (a singleton's): what it was the last time it was open may have closed since
    Component.onCompleted: { ConnectScreens.viewing = []; refresh() }
    Timer { interval: 2000; repeat: true; running: true; onTriggered: m.refresh() }
    Sh {
        id: viewersProc
        command: [m.cmdPath, "connect", "viewers", "--json"]
        onResult: text => { try { m.viewers = JSON.parse(text).viewers || [] } catch (e) { m.viewers = [] } }
    }
    Sh {
        id: companionProc
        command: ["sh", "-c", 'cat "$XDG_RUNTIME_DIR/nightdrive/companion-vnc/state.json" 2>/dev/null']
        onResult: text => { try { m.companion = JSON.parse(text) } catch (e) { m.companion = null } }
    }

    MenuHeader { width: parent.width; title: "Shared screens" }

    Column {
        visible: m.viewing.length > 0
        width: parent.width
        spacing: 2
        MenuSection { title: "Viewing"; bottomPadding: 4 }
        Repeater {
            model: m.viewing
            delegate: Item {
                id: screen
                required property var modelData
                readonly property alias row: viewRow
                readonly property alias closeButton: x
                width: parent.width
                height: viewRow.height
                MenuRow {
                    id: viewRow
                    width: parent.width
                    icon: "monitor"
                    label: screen.modelData.name
                    detail: m.since(screen.modelData.output, screen.modelData.since)
                    busy: !screen.modelData.open || ConnectScreens.isClosing(screen.modelData.name)
                    interactive: !busy   // no window to bring forward yet, or any more
                    reserve: x.reserve
                    onClicked: m.show(screen.modelData.name)
                }
                MenuRowButton {
                    id: x
                    row: viewRow
                    icon: "x"
                    iconSize: viewRow.checkIconSize   // as the ✕ of the rows below
                    visible: !ConnectScreens.isClosing(screen.modelData.name)
                    onClicked: m.closeScreen(screen.modelData.name)
                }
            }
        }
        MenuNote { text: "A click brings its window forward." }
    }

    Column {
        visible: m.sharing > 0
        width: parent.width
        spacing: 2
        MenuSection { title: "Sharing this screen"; apart: m.viewing.length > 0; bottomPadding: 4 }
        Repeater {
            model: m.viewers
            delegate: MenuRow {
                required property var modelData
                width: parent.width
                icon: "monitor"
                label: modelData.viewer
                detail: m.since(modelData.window ? "" : modelData.output, modelData.since)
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
        visible: m.sharing + m.viewing.length === 0
        text: "No other computer's screen is open here, and nobody is looking at this one."
    }

    MenuButton {
        visible: m.sharing > 1
        width: parent.width
        icon: "screen-share-off"
        label: "Stop all"
        danger: true
        onClicked: { m.viewers.forEach(v => m.stop(v.id)); if (m.companion) m.stopCompanion() }
    }
    MenuNote {
        visible: m.sharing > 0
        text: "A click on one stops it."
    }
}
