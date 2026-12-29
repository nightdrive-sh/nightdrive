import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// An app's settings over its window, laid out as Nightdrive's own Settings: the pages in a sidebar, and the picked one's rows beside it
// under its name. One size on every page, so that nothing jumps when the page changes; a longer page scrolls. In a narrow window the pages are tabs
// under the name, and the panel is as high as the page. What is put inside is the page's; its keys are the app's (Keys.onPressed), with step() for the arrows'
AppPanel {
    id: root
    property string title: "Settings"
    property var pages: []                  // [{ id, name, short (the tab's), glyph, tone: "warn" or "bad" for a dot: it needs the user }]
    property string page: pages.length ? pages[0].id : ""
    default property alias rows: body.data
    signal picked(string id)
    signal closeAsked()
    readonly property bool narrow: width < 640
    readonly property int at: Math.max(0, pages.findIndex(p => p.id === page))
    readonly property real room: height - 2 * margin
    function step(by) { const to = pages[at + by]; if (to) picked(to.id) }
    cardWidth: 860
    padX: 0; padY: 0
    onOutsideTapped: closeAsked()
    onPageChanged: flick.contentY = 0
    onVisibleChanged: if (visible) flick.contentY = 0

    // A field that takes the keys (Tab, the page's own call) comes into sight, as AppPanel does in a column of its own
    function showField() {
        const it = Window.activeFocusItem
        for (let q = it; q; q = q.parent) {
            if (q !== body) continue
            const y = it.mapToItem(body, 0, 0).y, end = y + it.height + 24 - flick.height
            if (y - 24 < flick.contentY) flick.contentY = Math.max(0, y - 24)
            else if (end > flick.contentY) flick.contentY = Math.min(Math.max(0, flick.contentHeight - flick.height), end)
            return
        }
    }
    Connections { target: root.Window.window; enabled: root.visible; function onActiveFocusItemChanged() { Qt.callLater(root.showField) } }

    Item {
        width: parent.width
        height: Math.min(root.room, root.narrow ? pane.begins + body.implicitHeight + 24 : 500)
        Rectangle {
            id: side
            visible: !root.narrow
            width: 226; height: parent.height
            topLeftRadius: root.cardRadius; bottomLeftRadius: root.cardRadius
            color: Qt.rgba(root.c.raised.r, root.c.raised.g, root.c.raised.b, 0.55)
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: root.c.divider }
            AppTitle { x: 24; y: 24; c: root.c; text: root.title }
            ColumnLayout {
                y: 66; width: parent.width - 1
                spacing: 2
                Repeater {
                    model: root.pages
                    AppNavRow {
                        id: row
                        required property var modelData
                        c: root.c
                        glyph: modelData.glyph; label: modelData.name; selected: modelData.id === root.page
                        labelInset: dot.visible ? 14 : 0
                        onClicked: root.picked(modelData.id)
                        SettingsDot { id: dot; anchors { right: parent.right; rightMargin: 13; verticalCenter: parent.verticalCenter } c: root.c; tone: row.modelData.tone || "" }
                    }
                }
            }
        }
        Item {
            id: pane
            readonly property int side_: root.narrow ? 20 : 26
            readonly property real begins: tabs.visible ? tabs.y + tabs.height + 14 : 64
            x: root.narrow ? 0 : side.width
            width: parent.width - x; height: parent.height
            Text {
                x: pane.side_; y: 22
                width: close.x - x - 8; elide: Text.ElideRight
                textFormat: Text.PlainText
                text: root.pages[root.at] ? root.pages[root.at].name : ""
                font.family: root.c.font; font.pixelSize: Theme.size.titleCompact; font.weight: Theme.weight.demibold; color: root.c.title
            }
            AppIconButton { id: close; x: parent.width - width - 14; y: 20; implicitWidth: 30; implicitHeight: 30; radius: 8; c: root.c; glyph: "x"; glyphSize: 17; tip: "Close"; keys: "Esc"; tipAlign: "right"; onClicked: root.closeAsked() }
            AppSegments {
                id: tabs
                visible: root.narrow
                x: pane.side_; y: 62; width: parent.width - 2 * x
                fills: true
                c: root.c
                options: root.pages.map(p => ({ label: p.short || p.name }))
                current: root.at
                onPicked: i => root.picked(root.pages[i].id)
            }
            Flickable {
                id: flick
                y: pane.begins; width: parent.width; height: parent.height - y
                contentHeight: body.implicitHeight + 24
                interactive: contentHeight > height + 0.5
                clip: interactive
                boundsBehavior: Flickable.StopAtBounds
                flickableDirection: Flickable.VerticalFlick
                TouchScroll { view: flick; enabled: flick.interactive }
                Column { id: body; x: pane.side_; width: flick.width - 2 * x; spacing: 14 }
            }
            Rectangle { visible: flick.interactive && flick.contentY > 1; y: flick.y; width: parent.width; height: 1; color: root.c.divider }
            Rectangle {
                visible: flick.interactive
                x: parent.width - 6; width: 3; radius: 1.5
                y: flick.y + flick.visibleArea.yPosition * flick.height
                height: Math.max(16, flick.visibleArea.heightRatio * flick.height)
                color: root.c.line
            }
        }
    }
}
