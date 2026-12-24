import QtQuick
import QtQuick.Layouts
import qs.kit

// The pages, each with its icon, as macOS's System Settings
AppSidebar {
    id: root
    property var pages: []
    property string page: ""
    signal picked(int index)
    title: "Settings"
    Repeater {
        model: root.pages
        delegate: AppNavRow {
            required property var modelData
            required property int index
            c: root.c
            glyph: modelData.glyph; label: modelData.name
            selected: root.page === modelData.id
            active: root.activeFocus
            onClicked: root.picked(index)
        }
    }
    Item { Layout.fillHeight: true }
}
