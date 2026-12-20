import QtQuick
import Quickshell.Widgets
import qs
import qs.kit

// Printed (#5442), on a model's page: its own prints, the latest first (`nightforge history --print ID --json`, the
// same lines as History), each its day, how long it took, how it ended and the finished print's photo when there is
// one. Only a few: "All in History" (H) shows the rest there, only this model's. A model never printed has none.
Column {
    id: list
    required property QtObject c
    required property var store
    required property string printId
    property bool active: true          // its page shows: read only then
    property int most: 3
    signal all(var h)                   // History, only this model's; h: the print to pick there, or null

    property var rows: []
    property string rowsOf: ""          // whose they are: another model's aren't shown while its own are read
    readonly property var shown: rowsOf === printId ? rows : []
    visible: shown.length > 0
    spacing: 4

    function read() {
        if (!printId || !active) return
        if (reader.job) { reader.again = true; return }
        const id = printId
        reader.run(["history", "--json", "--print", id], (d, error) => {
            if (!error && d) { list.rows = d; list.rowsOf = id }
            if (reader.again || id !== list.printId) { reader.again = false; list.read() }
        })
    }
    onPrintIdChanged: read()
    onActiveChanged: read()
    Connections {
        target: list.store
        function onListTextChanged() { list.read() }
        function onPrintingChanged() { list.read() }
    }
    AppCli { id: reader; property bool again: false; command: list.store.command; failure: list.store.failure }

    Text {
        text: "Printed"
        font.family: list.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
        color: list.c.dim
    }
    Repeater {
        model: list.shown.slice(0, list.most)
        Item {
            id: line
            required property var modelData
            readonly property var h: modelData
            readonly property var badge: list.store.badge(h, list.c)
            width: list.width; height: 40

            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: list.all(line.h) }
            Rectangle {
                anchors.fill: parent; anchors.leftMargin: -6; anchors.rightMargin: -6
                radius: 8; color: hover.hovered ? list.c.hover : "transparent"
            }
            // The finished print's photo; without one an empty square keeps the dates in line
            ClippingRectangle {                 // round corners that cut the photo too (#5523)
                id: square
                anchors.verticalCenter: parent.verticalCenter
                width: 34; height: 34; radius: 7
                color: list.c.raised
                Image {
                    id: photo
                    anchors.fill: parent
                    source: line.h.photo ? "file://" + line.h.photo.split("/").map(encodeURIComponent).join("/") : ""
                    sourceSize: Qt.size(96, 96)         // a camera's picture, shown small, would take the memory
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true; mipmap: true
                }
                Text {
                    visible: photo.status !== Image.Ready && photo.status !== Image.Loading
                    anchors.centerIn: parent
                    text: Icons.g("printer"); font.family: Icons.familyLight; font.pixelSize: 15; color: list.c.faint
                }
            }
            Text {
                anchors.left: square.right; anchors.leftMargin: 12
                anchors.right: badge.left; anchors.rightMargin: 10
                anchors.verticalCenter: parent.verticalCenter
                elide: Text.ElideRight
                text: [Regional.format(new Date(line.h.at * 1000), "short")]
                    .concat(line.h.seconds ? [list.store.duration(line.h.seconds)] : [],
                            line.h.guard && line.h.guard.looks ? ["Claude looked " + list.store.looks(line.h.guard)] : []).join("  ·  ")
                font.family: list.c.font; font.pixelSize: Theme.size.body
                color: list.c.text
            }
            AppBadge {
                id: badge
                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                c: list.c; text: line.badge.text; tint: line.badge.tint; strong: list.store.ended(line.h) === "running"
            }
        }
    }
    AppButton {
        x: -12                          // its glyph in line with the photos: a quiet button's pad is its own room
        c: list.c; quiet: true
        glyph: "history"
        label: list.shown.length > list.most ? "All " + list.shown.length + " in History" : "All in History"
        maxWidth: list.width
        tip: "Its prints in History"; keys: "H"; tipAlign: "left"
        onClicked: list.all(null)
    }
}
