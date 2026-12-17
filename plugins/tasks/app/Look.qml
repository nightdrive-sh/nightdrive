import QtQuick
import qs
import qs.kit

// Tasks's look: the kit's AppLook, whose values came from here (#3885), and what only Tasks' views add: Markdown.js's
// options for a task's note and Claude's replies (code blocks a shade up, headings a step above the text, no #tag
// links, as a #3174 is a task's number). compact is bound by the window (shell.qml).
AppLook {
    readonly property color code: codeBlock   // Markdown.js' boxed code blocks, as Claude's replies have them
    readonly property var headings: [0, Theme.px(19), Theme.size.large, Theme.size.lead, Theme.size.text, Theme.size.text, Theme.size.text]
    readonly property bool tags: false
}
