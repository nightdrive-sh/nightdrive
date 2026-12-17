import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Fmt.js" as Fmt

// The folder on show: where it is (a trail back to the place, each part a click away), its size in big figures, how it
// splits (SplitBar), and its entries biggest first (ItemRow). While a scan runs, its progress shows instead (ScanView).
// The window (shell.qml, `app`) holds the tree and the keys; this draws them.
Item {
    id: root
    required property QtObject c
    required property var app
    readonly property alias list: list
    readonly property alias listView: listView

    // The trail's parts from the place on; a long one shows its last parts after a …
    readonly property int shownParts: width < 640 ? 2 : 4

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            // Contacts' header (#3977): 36 high, level with the sidebar's logo, at the page's sides
            // The path's words at Tasks' indent (c.pad + 16 from the edge, #3977), the glyphs' right edge there too
            Layout.leftMargin: root.c.pad + 8; Layout.rightMargin: root.c.pad + 6
            Layout.topMargin: root.c.top - (root.c.compact ? 0 : 2) - 7     // level with the sidebar's logo (its titleY - 5)
            Layout.preferredHeight: 36
            spacing: 6
            AppIconButton {
                visible: root.app.trail.length > 1
                implicitWidth: 36; implicitHeight: 36; glyphSize: 17
                c: root.c; glyph: "arrow-left"; tip: "Up a folder"; keys: "←"
                onClicked: root.app.up()
            }
            Row {
                Layout.fillWidth: true
                Layout.leftMargin: root.app.trail.length > 1 ? 2 : 8
                clip: true
                spacing: 6
                Text {
                    visible: root.app.trail.length > root.shownParts
                    anchors.verticalCenter: parent.verticalCenter
                    text: "…  ›"; color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.text
                }
                Repeater {
                    model: root.app.trail.length
                    delegate: Row {
                        id: part
                        required property int index
                        readonly property bool last: index === root.app.trail.length - 1
                        visible: index >= root.app.trail.length - root.shownParts
                        anchors.verticalCenter: parent ? parent.verticalCenter : undefined
                        spacing: 6
                        Text {
                            textFormat: Text.PlainText
                            text: part.index === 0 ? root.app.placeName : root.app.trail[part.index].n
                            color: part.last ? root.c.title : partHover.hovered ? root.c.text : root.c.dim
                            font.family: root.c.font; font.pixelSize: Theme.size.text
                            font.weight: part.last ? Theme.weight.demibold : Theme.weight.normal
                            HoverHandler { id: partHover; enabled: !part.last; cursorShape: Qt.PointingHandCursor }
                            TapHandler { enabled: !part.last; onTapped: root.app.goTo(part.index) }
                        }
                        Text {
                            visible: !part.last
                            text: "›"; color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.text
                        }
                    }
                }
            }
            AppIconButton {
                visible: root.app.tree !== null
                implicitWidth: 36; implicitHeight: 36; glyphSize: 17
                c: root.c; glyph: "folder-open"; tip: "Show in Files"; keys: "o"; tipAlign: "right"
                onClicked: root.app.showInFiles(-1)
            }
            AppIconButton {
                implicitWidth: 36; implicitHeight: 36; glyphSize: 17
                c: root.c; glyph: "refresh-cw"; tip: "Scan again"; keys: "⌘R"; tipAlign: "right"
                onClicked: root.app.rescan()
            }
        }

        // The size, what it is of, and how it splits
        Column {
            Layout.fillWidth: true
            Layout.leftMargin: root.c.pad + 16; Layout.rightMargin: root.c.pad + 16; Layout.topMargin: 7     // where it was under the taller header
            visible: root.app.here !== null && !root.app.scanning
            spacing: 6
            Text {
                text: root.app.here ? Fmt.bytes(root.app.hereSize) : ""
                color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.px(30); font.weight: Theme.weight.normal; font.features: { "tnum": 1 }   // Light read thin in Inter (Jari, #3977)
            }
            Text {
                width: parent.width; elide: Text.ElideRight
                text: root.app.summary
                color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
            }
            Item { width: 1; height: 10 }
            SplitBar {
                width: parent.width
                c: root.c
                parts: root.app.parts
                total: root.app.hereSize
                onHotChanged: root.app.hot = hot
                onPicked: index => root.app.enter(index)
            }
        }

        // No line over the list (Jari, #3977): the room alone sets it apart
        Item { Layout.fillWidth: true; Layout.preferredHeight: 21; visible: root.app.here !== null && !root.app.scanning }

        FocusScope {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            focus: true
            Keys.onPressed: e => root.app.pressed(e)
            ListView {
                id: listView
                anchors.fill: parent
                anchors.leftMargin: root.c.pad; anchors.rightMargin: root.c.pad     // the rows' words at Tasks' indent with ItemRow's 16
                visible: !root.app.scanning
                clip: true
                model: root.app.rows
                currentIndex: root.app.current
                boundsBehavior: Flickable.StopAtBounds
                highlightMoveDuration: 0
                spacing: 2
                topMargin: 8; bottomMargin: 12
                TouchScroll { view: listView }
                delegate: ItemRow {
                    required property var modelData
                    required property int index
                    c: root.c
                    item: modelData
                    biggest: root.app.rows.length ? root.app.rows[0].s : 0
                    total: root.app.hereSize
                    tint: root.app.tints[index] || root.c.faint
                    hot: root.app.hot === index
                    selected: index === root.app.current
                    active: list.activeFocus && root.app.pane === "list"     // the sidebar's while it has the keys
                    onOpen: { root.app.current = index; root.app.enter(index) }
                }
            }
            // Nothing to list: an empty folder, one that couldn't be read, or no scan yet
            Text {
                visible: !root.app.scanning && root.app.rows.length === 0
                anchors.centerIn: parent
                width: parent.width - 48; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
                text: root.app.tree === null ? (root.app.scanner.error || "")
                    : root.app.here && root.app.here.u ? "This folder couldn't be read: it isn't yours"
                    : "Nothing in this folder"
                color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.small
            }
            ScanView {
                visible: root.app.scanning
                anchors.centerIn: parent
                width: Math.min(parent.width - 48, 440)
                c: root.c
                scanner: root.app.scanner
                what: root.app.scanner.graft ? root.app.scanner.path.split("/").pop() : root.app.placeName
                onStop: root.app.stopScan()
            }
        }

        // When it was scanned, and what was left out (what just happened is the window's toast)
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            Layout.leftMargin: root.c.pad + 16; Layout.rightMargin: root.c.pad + 16; Layout.bottomMargin: 18; Layout.topMargin: 6
            elide: Text.ElideRight
            text: root.app.scanNote
            color: root.c.faint
            font.family: root.c.font; font.pixelSize: Theme.size.caption
        }
    }
}
