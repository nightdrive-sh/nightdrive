import QtQuick
import Quickshell.Widgets
import qs
import qs.kit

// A print in History (#5441): the finished print's photo or the model's picture, the model's name ("deleted" once it went
// to the trash), when it began and how long it took, its material and copies; at the right how it ended, as a badge, and
// what the user said of it. In a narrow window the badge comes under the name and the answer goes. A click on the picture
// shows it big (#5523: HistoryView.look).
AppRow {
    id: row
    required property var modelData
    required property int index
    required property var store
    readonly property var h: modelData
    readonly property bool narrow: width < 480
    signal picked()
    signal opened()
    signal looked()                     // its picture, big
    implicitHeight: 64

    TapHandler { onTapped: row.picked(); onDoubleTapped: row.opened() }

    readonly property string ended: store.ended(h)
    readonly property var badge: store.badge(h, c)
    // What the user said: their own words, else the answer picked; "came out right" too, as it is an answer
    readonly property string answer: h.state !== "done" ? (h.why || "")
        : h.note ? h.note : h.rating === "yes" ? "came out right" : store.flaws[h.rating] || ""
    readonly property string when: {
        const d = new Date(h.at * 1000)
        return Regional.format(d, "short") + " " + Regional.format(d, "time")
    }
    readonly property string amount: h.models ? store.amount({ parts: new Array(h.models) }, 0) : store.copies(h.copies || 1)

    // ClippingRectangle: a Rectangle's clip is square, so a photo filling it had sharp corners (#5523)
    ClippingRectangle {
        id: picture
        x: 10; anchors.verticalCenter: parent.verticalCenter
        width: 46; height: 46; radius: 8
        color: row.c.raised
        Image {
            id: image
            // A photo fills its square; the model's picture keeps its margin, as the library's
            anchors.fill: parent; anchors.margins: row.h.photo ? 0 : 4
            source: row.h.image ? "file://" + row.h.image.split("/").map(encodeURIComponent).join("/") : ""
            sourceSize: Qt.size(128, 128)       // a camera's picture, shown small, would take the memory
            fillMode: row.h.photo ? Image.PreserveAspectCrop : Image.PreserveAspectFit
            asynchronous: true; mipmap: true
            opacity: row.h.deleted ? 0.5 : 1
        }
        Text {
            visible: image.status !== Image.Ready && image.status !== Image.Loading
            anchors.centerIn: parent
            text: Icons.g("box"); font.family: Icons.familyLight; font.pixelSize: 18; color: row.c.faint
        }
        // A MouseArea rather than a handler: it takes the press, so the row's double tap doesn't open the model's page
        // under the picture
        MouseArea {
            anchors.fill: parent
            enabled: image.status === Image.Ready
            cursorShape: Qt.PointingHandCursor
            onClicked: { row.picked(); row.looked() }
        }
    }
    Column {
        anchors.left: picture.right; anchors.leftMargin: 14
        anchors.right: row.narrow ? parent.right : right.left; anchors.rightMargin: 14
        anchors.verticalCenter: parent.verticalCenter
        spacing: 3
        Row {
            width: parent.width
            spacing: 8
            Text {
                width: Math.min(implicitWidth, parent.width - (gone.visible ? gone.implicitWidth + 8 : 0))
                elide: Text.ElideRight; textFormat: Text.PlainText
                text: row.h.name
                font.family: row.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
                color: row.h.deleted ? row.c.dim : row.c.title
            }
            Text {
                id: gone
                visible: row.h.deleted
                anchors.baseline: parent.children[0].baseline
                text: "deleted"
                font.family: row.c.font; font.pixelSize: Theme.size.small; font.italic: true
                color: row.c.faint
            }
        }
        Text {
            width: parent.width
            elide: Text.ElideRight
            text: [row.when].concat(row.h.seconds ? [row.store.duration(row.h.seconds)] : [],
                                    [row.store.materialName(row.h.material), row.amount],
                                    row.h.guard && row.h.guard.looks ? ["Claude looked " + row.store.looks(row.h.guard)] : []).join("  ·  ")
            font.family: row.c.font; font.pixelSize: Theme.size.body
            color: row.c.dim
        }
        AppBadge { visible: row.narrow && shown; c: row.c; text: row.badge.text; tint: row.badge.tint; strong: row.ended === "running" }
    }
    Column {
        id: right
        visible: !row.narrow
        width: Math.min(implicitWidth, row.width * 0.4)
        anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter
        spacing: 5
        AppBadge {
            anchors.right: parent.right
            c: row.c; text: row.badge.text; tint: row.badge.tint; strong: row.ended === "running"
        }
        Text {
            visible: row.answer !== ""
            anchors.right: parent.right
            width: Math.min(implicitWidth, row.width * 0.4)
            horizontalAlignment: Text.AlignRight
            elide: Text.ElideRight; textFormat: Text.PlainText
            text: row.answer
            font.family: row.c.font; font.pixelSize: Theme.size.small
            color: row.h.state === "failed" ? row.c.danger : row.c.dim
        }
    }
}
