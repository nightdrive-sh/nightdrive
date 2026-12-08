import QtQuick
import qs
import qs.kit

// The print that begins later (#4584), at the foot of the library and of a print's page, where PrintBar is once it has
// begun: when it starts and is ready, whether this computer has to be on for it, and Cancel.
Rectangle {
    id: bar
    required property QtObject c
    required property var store
    signal cancelled()
    readonly property var w: store.waiting
    implicitHeight: 68
    color: Qt.rgba(c.raised.r, c.raised.g, c.raised.b, 0.55)
    Rectangle { width: parent.width; height: 1; color: bar.c.divider }

    Column {
        x: bar.c.pad + 16
        anchors.verticalCenter: parent.verticalCenter
        width: cancel.x - x - 12
        spacing: 4
        Text {
            width: parent.width
            elide: Text.ElideRight; textFormat: Text.PlainText
            text: bar.w ? bar.w.name + (bar.w.copies > 1 ? " × " + bar.w.copies : "") : ""
            font.family: bar.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
            color: bar.c.title
        }
        Text {
            width: parent.width
            elide: Text.ElideRight
            text: bar.w ? ["starts " + bar.store.when(bar.w.start * 1000), "ready " + bar.store.when(bar.w.ready * 1000),
                           bar.w.by === "here" ? "keep this computer on" : "this computer may sleep"].join("  ·  ") : ""
            font.family: bar.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }; color: bar.c.dim
        }
    }
    AppButton {
        id: cancel
        anchors.right: parent.right; anchors.rightMargin: bar.c.pad + 16
        anchors.verticalCenter: parent.verticalCenter
        compact: bar.width < 520
        c: bar.c; glyph: "x"; label: "Cancel"; tip: "Don't print it"; keys: "⇧S"; tipAlign: "right"
        enabled: !bar.store.busy
        onClicked: bar.cancelled()
    }
}
