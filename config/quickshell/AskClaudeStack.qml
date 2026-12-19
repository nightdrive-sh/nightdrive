import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland
import "AskClaudePlace.js" as Place

// Ask Claude's own surface (#5486): its field (and the conversation's card above it) at the bottom centre of the
// focused screen, lift px above the bottom bar or the screen's edge, bar or no bar. It used to be ToastStack's bottom
// card, on the main screen, floating above the bottom bar's button at the screen's right end; that corner was awkward
// to look at (#5477).
// The card can be dragged by its empty parts (AskClaudePanel's dragged): where it was left is kept per screen, in
// placeFile, and a double click there brings it back to the centre (recentred).
// As ToastStack does for a card that takes the keys: the whole screen's clicks, so one beside the card closes it
// (outsideClicked), and the keyboard; drawn once its first frame with the keys is on screen (the launcher's hand-off).
PanelWindow {
    id: stack
    default property alias cards: holder.data
    readonly property var card: holder.children.length ? holder.children[0] : null
    readonly property bool shown: card !== null && card.shown
    readonly property bool keys: shown && card.takesKeys

    // --- Tunables ---
    readonly property int lift: 18        // the field's gap above the bottom bar (the demo's --field-lift)
    readonly property int margin: 8       // the least room to a screen's edge, dragged or grown
    readonly property int recentreMs: 300 // a double click's glide back to the centre
    readonly property string placeFile: Quickshell.env("HOME") + "/.local/state/nightdrive/ask-claude-place.json"

    // The screen it shows on, chosen while hidden (as ToastStack's followFocus, #2062): the focused one at the moment
    // it opens; while shown it stays put, so focus moving doesn't carry it along
    function followFocus() {
        if (shown) return
        const f = Hyprland.focusedMonitor
        const s = (f && Quickshell.screens.find(x => x.name === f.name)) || Quickshell.screens[0]
        if (s && screen !== s) screen = s
    }
    Component.onCompleted: followFocus()
    // A drag never finished (its release lost) doesn't carry over to the next opening
    onShownChanged: {
        if (!shown && dragFrom !== null) { dragFrom = null; off = places[screenName] || { x: 0, y: 0 } }
        followFocus()
    }
    Connections {
        target: Hyprland
        function onFocusedMonitorChanged() { stack.followFocus() }
    }

    visible: shown
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "nightdrive-ask-claude"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: keys ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
    mask: keys ? everything : nothing
    Region { id: nothing }
    Region { id: everything; item: catcher }

    property bool drawPending: false
    onKeysChanged: drawPending = keys
    Connections {
        target: holder.Window.window
        function onFrameSwapped() {
            if (!stack.drawPending) return
            stack.drawPending = false
            if (stack.card) stack.card.drawn()
        }
    }

    MouseArea {
        id: catcher
        anchors.fill: parent
        enabled: stack.keys
        onClicked: if (stack.card) stack.card.outsideClicked()
    }

    // --- Where it is ---
    readonly property string screenName: screen ? screen.name : ""
    property var places: ({})             // { SCREEN: { x, y } }: the offsets from the centre, as saved
    property var dragFrom: null           // the offset when a drag began
    property var off: ({ x: 0, y: 0 })   // this screen's, live while dragging
    onScreenNameChanged: off = places[screenName] || { x: 0, y: 0 }
    onPlacesChanged: if (dragFrom === null) off = places[screenName] || { x: 0, y: 0 }
    // The bottom bar on this screen: the field stands on it (Claude.barVisible, as ToastStack's overBar)
    readonly property int bottomInset: Claude.barVisible && Claude.barScreen === screenName ? Theme.barHeight : 0
    function geometry() {
        return { screenW: width, screenH: height, bottomInset: bottomInset, w: holder.width, h: holder.height,
                 lift: lift, margin: margin, off: off }
    }
    readonly property var at: Place.place(geometry())

    function save() {
        view.setText(JSON.stringify(places) + "\n")
    }
    FileView {
        id: view
        atomicWrites: true
        path: stack.placeFile; watchChanges: true; onFileChanged: reload(); printErrors: false
        onLoaded: stack.places = Place.parse(text())
        onLoadFailed: stack.places = {}
    }
    Connections {
        target: stack.card
        ignoreUnknownSignals: true
        // dx, dy: since the press; done: let go, and the place (as shown, kept on screen) is saved
        function onDragged(dx, dy, done) {
            // From where it shows, which a grown card pushed in from an edge may not be where its offset says: else
            // the pointer moved it only once past the difference (review)
            if (stack.dragFrom === null) stack.dragFrom = Place.offsetOf(stack.geometry(), stack.at.x, stack.at.y)
            stack.off = { x: stack.dragFrom.x + dx, y: stack.dragFrom.y + dy }
            if (!done) return
            const kept = Place.offsetOf(stack.geometry(), stack.at.x, stack.at.y)
            stack.dragFrom = null
            stack.off = kept
            stack.places = Object.assign({}, stack.places, { [stack.screenName]: kept })
            stack.save()
        }
        function onRecentred() {
            stack.dragFrom = null
            const p = Object.assign({}, stack.places)
            delete p[stack.screenName]
            glide.start()
            stack.places = p
            stack.off = { x: 0, y: 0 }
            stack.save()
        }
    }
    // Only a double click's way back glides; a drag follows the pointer, and a growing card moves with its own height
    Timer { id: glide; interval: stack.recentreMs }

    // As wide and tall as its card, which centres itself in it
    Item {
        id: holder
        width: Array.from(children).reduce((w, c) => Math.max(w, c.width), 0)
        height: childrenRect.height
        x: stack.at.x
        y: stack.at.y
        Behavior on x { enabled: glide.running; NumberAnimation { duration: stack.recentreMs; easing.type: Easing.OutCubic } }
        Behavior on y { enabled: glide.running; NumberAnimation { duration: stack.recentreMs; easing.type: Easing.OutCubic } }
    }
}
