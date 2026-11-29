import QtQuick
import qs
import qs.kit

// Tasks's look: the kit's AppLook, whose values came from here (#3885), and what only Tasks' views add: Markdown.js's
// options for a task's note and Claude's replies (code blocks a shade up, headings a step above the text, no #tag
// links, as a #3174 is a task's number). compact is bound by the window (shell.qml).
AppLook {
    readonly property color code: Qt.lighter(solid, 1.5)
    readonly property var headings: [0, 19, 16, 15, 14, 14, 14]
    readonly property bool tags: false
}
