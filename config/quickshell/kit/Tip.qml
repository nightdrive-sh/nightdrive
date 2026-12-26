import QtQuick
import qs

// A button's tip: what it does and its key, shown once the pointer has rested on it (delay). A link's too (AppText.linkTip). Place it with x and y
// beside the button, and bind hovered to the button's HoverHandler.
// It stays where it is put only as a place: once shown, the bubble moves up to the window's content item, so it draws
// over everything in the window (a list or a pane that comes later in the tree, a parent that clips) and is kept inside
// the window's edges. A z on the button alone can't do that: it only lifts it over its own siblings.
// Part of the apps' kit (README.md).
Item {
    id: root
    required property QtObject c
    property string text
    property string keys
    property bool hovered: false
    property real maxWidth: 0              // a longer text is cut short with …; 0: as long as it is
    property bool wrap: false              // past maxWidth it goes on to the next line instead (a sentence or two)
    readonly property int delay: 500       // ms under the pointer before it shows
    readonly property int edge: 6          // kept this far inside the window
    Timer { id: wait; interval: root.delay; running: root.hovered && root.text !== "" }
    readonly property bool shown: hovered && !wait.running && text !== ""
    // The same size as the bubble, so x: parent.width - width and y: -height - 8 still place it
    implicitWidth: bubble.implicitWidth; implicitHeight: bubble.implicitHeight

    property Item over: Window.window ? Window.window.contentItem : null    // not readonly only for onDestruction below
    onShownChanged: if (shown) place()
    function place() {
        if (!over) return
        const p = root.mapToItem(over, 0, 0)
        bubble.x = Math.max(edge, Math.min(p.x, over.width - bubble.width - edge))
        bubble.y = Math.max(edge, Math.min(p.y, over.height - bubble.height - edge))
    }

    // On a reload the window's look goes before the tips in it, and what is bound to c is set once more (over too, in an
    // open window). The tip's context is gone by then, so Qt gives undefined without running the binding, and no ?? in it
    // helps: each logged a warning (#6057). Its own value written to it here, before anything is destroyed, takes the
    // binding away. A new binding on c or the window goes here too
    Component.onDestruction: {
        root.over = root.over
        bubble.color = bubble.color; bubble.border.color = bubble.border.color
        label.color = label.color; label.font.family = label.font.family
    }

    Rectangle {
        id: bubble
        parent: root.shown && root.over ? root.over : root
        visible: root.shown
        z: 1000
        implicitWidth: row.implicitWidth + 20; implicitHeight: root.wrap ? Math.max(32, row.implicitHeight + 16) : 32
        width: implicitWidth; height: implicitHeight
        radius: 8
        // A look (c) destroyed while the tip lives on leaves null here: the ?. and ?? keep that out of the log (#5936)
        color: root.c?.solid ?? "transparent"
        border.color: root.c?.line ?? "transparent"
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 10
            Text {
                id: label
                anchors.verticalCenter: parent.verticalCenter
                width: root.maxWidth > 0 ? Math.min(implicitWidth, root.maxWidth) : implicitWidth
                elide: root.wrap ? Text.ElideNone : Text.ElideRight
                wrapMode: root.wrap ? Text.WordWrap : Text.NoWrap
                textFormat: Text.PlainText       // a tip can be data (a sender's address or path): never HTML
                text: root.text; color: root.c?.text ?? Theme.text; font.family: root.c?.font ?? Theme.font; font.pixelSize: Theme.size.small
            }
            KeyCap { anchors.verticalCenter: parent.verticalCenter; visible: root.keys !== ""; keys: root.keys }
        }
    }
}
