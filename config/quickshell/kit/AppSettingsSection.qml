import QtQuick
import qs
import qs.kit

// Rows that belong together, under a heading
Column {
    id: root
    required property QtObject c
    property string title
    width: parent ? parent.width : 0
    topPadding: title ? 4 : 0
    AppSectionTitle { visible: root.title !== ""; c: root.c; text: root.title; bottomPadding: 4 }
}
