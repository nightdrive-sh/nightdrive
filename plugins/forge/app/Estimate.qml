import QtQuick
import qs

// What the choices cost: the time and when it would be ready, the filament, the layers. While they are sliced again the
// last numbers stay, dimmed, so the page doesn't jump; a first slice, or one that failed, says so in their place.
Item {
    id: root
    required property QtObject c
    required property var store
    required property var draft
    readonly property var e: draft.item ? draft.item.estimate : null
    implicitHeight: 44

    component Figure: Column {
        property string big
        property string small
        spacing: 2
        Text {
            text: parent.big
            font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium
            font.features: { "tnum": 1 }
            color: root.c.title
        }
        Text { text: parent.small; font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim }
    }
    Row {
        visible: root.e !== null && root.draft.error === ""
        spacing: root.width < 300 ? 18 : 28
        opacity: root.draft.fresh ? 1 : 0.45
        Behavior on opacity { NumberAnimation { duration: 150 } }
        Figure {
            big: root.e ? root.store.duration(root.e.seconds) : ""
            small: root.e && root.e.seconds ? "ready " + root.store.ready(root.e.seconds) : ""
        }
        Figure { big: root.e ? root.store.grams(root.e.grams) : ""; small: "filament" }
        Figure { big: root.e ? root.e.layers : ""; small: "layers" }
    }
    Text {
        visible: root.e === null || root.draft.error !== ""
        width: parent.width; height: parent.height
        verticalAlignment: Text.AlignVCenter
        wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; textFormat: Text.PlainText
        text: root.draft.error || "Working out the time and filament…"
        font.family: root.c.font; font.pixelSize: Theme.size.small
        color: root.draft.error ? root.c.danger : root.c.dim
    }
}
