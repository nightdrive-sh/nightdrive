import QtQuick
import qs
import qs.kit

// The print under way, at the foot of the library and of a print's page: what it is, how far, and when it is ready. A click shows it (Printing).
Rectangle {
    id: bar
    required property QtObject c
    required property var store
    signal clicked()
    readonly property var s: store.printer
    readonly property bool narrow: width < 520
    implicitHeight: 68
    color: hover.hovered ? c.hover : Qt.rgba(c.raised.r, c.raised.g, c.raised.b, 0.55)
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: bar.clicked() }
    Rectangle { width: parent.width; height: 1; color: bar.c.divider }

    Text {
        id: name
        x: bar.c.pad + 16
        y: bar.narrow ? 12 : (parent.height - height) / 2
        width: bar.narrow ? parent.width - 2 * x : Math.min(implicitWidth, parent.width * 0.45 - x)
        elide: Text.ElideRight; textFormat: Text.PlainText
        text: (bar.s.name || "") + (bar.s.copies > 1 ? " × " + bar.s.copies : "")
        font.family: bar.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
        color: bar.c.title
    }
    Column {
        anchors.right: parent.right; anchors.rightMargin: bar.c.pad + 16
        width: bar.narrow ? parent.width - 2 * name.x : parent.width * 0.42
        y: bar.narrow ? name.y + name.height + 6 : (parent.height - height) / 2
        spacing: bar.narrow ? 4 : 8
        AppProgress { width: parent.width; c: bar.c; value: (bar.s.progress || 0) / 100; tint: bar.s.state === "paused" ? bar.c.dim : bar.c.primary }
        Item {
            width: parent.width; height: pct.height
            Text {
                id: pct
                text: Math.round(bar.s.progress || 0) + " %"
                font.family: bar.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
                color: bar.c.dim
            }
            Text {
                anchors.right: parent.right
                text: bar.s.state === "paused" ? "paused" : bar.s.left == null ? ""      // undefined until the status has come
                    : bar.store.duration(bar.s.left) + " left  ·  ready " + bar.store.ready(bar.s.left)
                font.family: bar.c.font; font.pixelSize: Theme.size.small; color: bar.c.dim
            }
        }
    }
}
