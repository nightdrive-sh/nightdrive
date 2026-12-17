import QtQuick
import qs
import qs.kit

// The search (/, ⌘F, `tasks search`) in the heading's place (#3874): the kit's field over every project, how many it
// found, and a button to end it. ⏎ and ↓ give the keys to the tasks found, Esc ends the search and the view picked
// before comes back (shell.qml). The words are the window's (query), so `tasks search WORDS` can put them in.
Item {
    id: bar
    required property var c
    property string query: ""
    property int count: 0
    readonly property bool typing: field.activeFocus
    signal edited(string text)
    signal toList()
    signal closed()
    implicitHeight: 44

    function focusField() { field.forceActiveFocus() }
    onQueryChanged: if (field.text !== query) field.text = query

    Rectangle {
        anchors.fill: parent
        radius: 12
        color: bar.c.raised
        border.width: 1
        border.color: field.activeFocus ? Qt.rgba(bar.c.primary.r, bar.c.primary.g, bar.c.primary.b, 0.6) : bar.c.divider
    }
    AppSearchField {
        id: field
        anchors.left: parent.left; anchors.leftMargin: 16
        anchors.right: found.visible ? found.left : close.left; anchors.rightMargin: 12
        anchors.verticalCenter: parent.verticalCenter
        c: bar.c
        pixelSize: Theme.size.lead
        placeholder: "Search every project: words in a title or note, or #42"
        onEdited: bar.edited(text)
        onReturnPressed: bar.toList()
        onDownPressed: bar.toList()
        onEscapePressed: bar.closed()
    }
    Text {
        id: found
        anchors.right: close.left; anchors.rightMargin: 10
        anchors.verticalCenter: parent.verticalCenter
        visible: bar.query.trim() !== ""
        text: bar.count + " found"
        font.family: bar.c.font; font.pixelSize: Theme.size.small
        color: bar.c.faint
    }
    AppIconButton {
        id: close
        anchors.right: parent.right; anchors.rightMargin: 8
        anchors.verticalCenter: parent.verticalCenter
        c: bar.c; glyph: "x"; tip: "End the search"; keys: "Esc"; tipAlign: "right"
        onClicked: bar.closed()
    }
}
