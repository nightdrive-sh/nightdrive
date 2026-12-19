import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland

// The toasts' place: one surface at the top centre, just below the bar, on the focused screen or the main one (onMain),
// with the shown cards (Toast.qml) stacked downwards in the order they're declared in shell.qml.
// Toasts don't take input, so the surface lets clicks through and has no keyboard; a clickable card takes the clicks
// on itself (clickable). A card answered with keys (HoldCard) sets takesKeys: then the surface takes the keyboard as
// the launcher does, and the whole screen's clicks, so a click beside the card is its outsideClicked rather than one in
// the window under it. (Ask Claude, which is written in, has a surface of its own: AskClaudeStack, #5486.)
PanelWindow {
    id: stack
    default property alias cards: column.data
    readonly property var all: Array.from(column.children)
    readonly property bool anyShown: all.some(c => c.shown)
    readonly property var keyCard: all.find(c => c.shown && c.takesKeys) || null
    readonly property var clickCard: all.find(c => c.shown && c.clickable) || null

    // The whole screen, so the click catcher can cover it; nothing but the cards is drawn, and without a keyCard the
    // input region is the clickable card or nothing
    visible: anyShown
    // On the main screen (MainScreen.qml), not the focused one: volume and brightness, reminders (#3741).
    // A binding, not place(): assigned by hand, a screen equal to the one Quickshell reports for a surface not yet
    // given one was never passed on, and Hyprland put it on the focused screen after all. It follows a new main
    // screen (made main, or the old one unplugged) at once, shown or not.
    property bool onMain: false
    screen: onMain ? MainScreen.screen : null
    // Else the screen it will show on, chosen while hidden (#2062): left to Hyprland, the surface learned its screen
    // only once mapped, so the first frame was laid out for the previous screen and the card jumped a frame later. While shown it stays put, so focus moving doesn't carry a card along.
    function followFocus() {
        if (anyShown || onMain) return
        const f = Hyprland.focusedMonitor
        const s = (f && Quickshell.screens.find(x => x.name === f.name)) || Quickshell.screens[0]
        if (s && screen !== s) screen = s
    }
    Component.onCompleted: followFocus()
    onAnyShownChanged: followFocus()
    Connections {
        target: Hyprland
        enabled: !stack.onMain
        function onFocusedMonitorChanged() { stack.followFocus() }
    }
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "nightdrive-toast"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: keyCard ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
    mask: keyCard ? everything : clickCard ? oneCard : nothing

    Region { id: nothing }
    Region { id: everything; item: catcher }
    Region { id: oneCard; item: stack.clickCard }

    MouseArea {
        id: catcher
        anchors.fill: parent
        enabled: stack.keyCard !== null
        onClicked: if (stack.keyCard) stack.keyCard.outsideClicked()
    }

    Column {
        id: column
        anchors { top: parent.top; topMargin: Theme.barHeight + 8; horizontalCenter: parent.horizontalCenter }
        spacing: 8
    }
}
