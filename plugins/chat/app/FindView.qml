import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// Find a channel (#5147): one field, and the channels of every network the app knows under it, the biggest first,
// each with what it is about and how many are there; the network only small, at the right. A channel already joined
// says so, and opens. Last, for a place not on any of them: Add a server…
Item {
    id: root
    required property QtObject c
    required property QtObject chat
    property bool onePane: false
    property int current: 0
    readonly property alias searchField: field
    readonly property var results: chat.search(field.text)
    readonly property int count: results.length + 1         // and Add a server…
    signal picked(var channel)
    signal addServer()
    signal back()
    function focusField() { field.forceActiveFocus() }
    function reset() { field.text = ""; current = 0; list.positionViewAtBeginning() }
    function choose(i) { if (i >= results.length) addServer(); else picked(results[i]) }
    function step(d) { current = Math.max(0, Math.min(count - 1, current + d)); list.positionViewAtIndex(current, ListView.Contain) }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        AppPageHeader {
            Layout.fillWidth: true
            c: root.c
            title: "Find a channel"
            subtitle: root.chat.directoryNote || "Places to talk about something. Join one to read along and write."
            AppIconButton {
                visible: root.onePane
                c: root.c; glyph: "arrow-left"; tip: "Back"; keys: "Esc"
                onClicked: root.back()
            }
            Item { width: 44; height: 1 }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.leftMargin: root.c.pad + 2; Layout.rightMargin: root.c.pad + 2
            Layout.topMargin: 18
            implicitHeight: 42
            radius: 10
            color: root.c.raised
            AppSearchField {
                id: field
                anchors.fill: parent
                anchors.leftMargin: 14; anchors.rightMargin: 14
                c: root.c
                placeholder: "Search by name or topic"
                onEdited: root.current = 0
                onDownPressed: root.step(1)
                onReturnPressed: root.choose(root.current)
                onEscapePressed: root.back()
                keyFilter: e => {
                    if (e.key === Qt.Key_Up) { root.step(-1); e.accepted = true }
                    else if (e.key === Qt.Key_PageDown) { root.step(8); e.accepted = true }
                    else if (e.key === Qt.Key_PageUp) { root.step(-8); e.accepted = true }
                }
            }
        }
        ListView {
            id: list
            TouchScroll { view: list }
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.topMargin: 10
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: root.results.concat([{ server: true }])
            // In an Item: a vertical ListView puts each delegate at its left edge, so the row's margins are its place inside
            delegate: Item {
                id: slot
                required property var modelData
                required property int index
                width: list.width
                height: row.height + 2
                AppRow {
                    id: row
                    readonly property var modelData: slot.modelData
                    readonly property int index: slot.index
                    c: root.c
                    x: root.c.pad + 2
                    width: list.width - x - root.c.pad - 2
                    height: modelData.server ? 48 : 62
                    selected: index === root.current
                    TapHandler { onTapped: { root.current = row.index; root.choose(row.index) } }
                    // A channel: its name, the network small at the right, the topic under; the count past them
                    Column {
                        visible: !row.modelData.server
                        x: 14; anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - x - people.width - 28
                        spacing: 4
                        Row {
                            spacing: 8
                            Text {
                                id: name
                                textFormat: Text.PlainText
                                text: row.modelData.name || ""
                                font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium
                                color: root.c.title
                            }
                            Text {
                                anchors.baseline: name.baseline
                                textFormat: Text.PlainText
                                text: row.modelData.joined ? "Joined" : ""
                                font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.medium
                                color: root.c.ok
                            }
                        }
                        Text {
                            width: parent.width
                            elide: Text.ElideRight
                            textFormat: Text.PlainText
                            text: row.modelData.topic || ""
                            font.family: root.c.font; font.pixelSize: Theme.size.body
                            color: root.c.dim
                        }
                    }
                    Column {
                        id: people
                        visible: !row.modelData.server
                        anchors.right: parent.right; anchors.rightMargin: 14
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 4
                        Row {
                            anchors.right: parent.right
                            spacing: 5
                            Text {
                                text: Icons.g("users"); font.family: Icons.familyLight; font.pixelSize: 13
                                color: root.c.dim; anchors.verticalCenter: parent.verticalCenter
                            }
                            Text {
                                textFormat: Text.PlainText
                                text: row.modelData.people ? row.modelData.people.toLocaleString(Qt.locale(), "f", 0) : ""
                                font.family: root.c.font; font.pixelSize: Theme.size.body
                                font.features: { "tnum": 1 }
                                color: root.c.text
                            }
                        }
                        Text {
                            anchors.right: parent.right
                            textFormat: Text.PlainText
                            text: row.modelData.networkName || ""
                            font.family: root.c.font; font.pixelSize: Theme.size.caption
                            color: root.c.faint
                        }
                    }
                    // Last: a place on no network listed here
                    Row {
                        visible: !!row.modelData.server
                        x: 14; anchors.verticalCenter: parent.verticalCenter
                        spacing: 10
                        Text {
                            text: Icons.g("plus"); font.family: Icons.familyLight; font.pixelSize: 16
                            color: root.c.dim; anchors.verticalCenter: parent.verticalCenter
                        }
                        Text {
                            textFormat: Text.PlainText
                            text: "Add a server…"
                            font.family: root.c.font; font.pixelSize: Theme.size.body
                            color: root.c.text
                        }
                    }
                }
            }
        }
    }
}
