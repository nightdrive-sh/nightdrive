import QtQuick
import qs

// TasksNew's look (PLAN.md › The window): the desktop's theme colours as the kit's AppLook has them, but Inter
// instead of the desktop's monospace, and more room. It has AppLook's names, so the kit's parts and Markdown.js take
// it as their `c`.
QtObject {
    // Inter: Fedora's rsms-inter-fonts names the family "Inter"; the variable one is "Inter Variable"
    readonly property string font: {
        const all = Qt.fontFamilies()
        return all.indexOf("Inter") >= 0 ? "Inter" : all.indexOf("Inter Variable") >= 0 ? "Inter Variable" : Theme.font
    }
    readonly property string mono: Theme.font   // numbers and code keep the desktop's monospace

    readonly property color bg: Theme.launcherBg
    readonly property color solid: Qt.rgba(bg.r, bg.g, bg.b, 1)
    readonly property color raised: Qt.lighter(solid, 1.35)          // the sidebar, a card, the message field
    readonly property color line: Qt.lighter(solid, 1.6)
    readonly property color divider: Qt.rgba(line.r, line.g, line.b, 0.55)
    readonly property color sel: Theme.sel
    readonly property color hover: Qt.rgba(sel.r, sel.g, sel.b, 0.45)
    readonly property color text: Theme.text
    readonly property color body: Qt.lighter(text, 1.06)
    readonly property color dim: Theme.dim
    readonly property color faint: Qt.darker(dim, 1.4)
    readonly property color accent: Theme.accent
    readonly property color primary: Theme.primary
    readonly property color title: Theme.title
    readonly property color danger: Theme.danger
    readonly property color warning: Theme.warning
    readonly property color ok: Theme.ok
    readonly property color scrim: Qt.rgba(Theme.bg.r, Theme.bg.g, Theme.bg.b, 0.7)
    // Markdown.js: code blocks a shade up, headings a step above the text, no #tag links (a #3174 is a task's number)
    readonly property color code: Qt.lighter(solid, 1.5)
    readonly property var headings: [0, 19, 16, 15, 14, 14, 14]
    readonly property bool tags: false

    // The room
    readonly property int pad: 32           // the pages' sides
    readonly property int radius: 10
    readonly property int textSize: 14
    readonly property int titleSize: 26     // a page's heading
}
