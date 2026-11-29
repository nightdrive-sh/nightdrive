import QtQuick
import qs
import qs.kit

// Tasks's look (PLAN.md › The window): the desktop's theme colours as the kit's AppLook has them, the desktop's
// font, and more room. It has AppLook's names, so the kit's parts and Markdown.js take it as their `c`.
QtObject {
    // Nightdrive's own monospace, for numbers and code: the theme has one font, which may be a proportional one (Inter)
    readonly property string monoFamily: "JetBrains Mono"

    readonly property string font: Theme.font   // the desktop's: `nightdrive theme font`, Settings › Theme › Font
    readonly property string mono: monoFamily

    readonly property color bg: Theme.launcherBg
    readonly property color solid: Qt.rgba(bg.r, bg.g, bg.b, 1)
    readonly property color raised: Qt.lighter(solid, 1.35)          // the sidebar, a card, the message field
    readonly property color line: Qt.lighter(solid, 1.6)
    readonly property color divider: Qt.rgba(line.r, line.g, line.b, 0.55)
    readonly property color sel: Theme.sel
    // The keys' row as the kit's apps show it (AppRow, AppNavRow, AppPointer): its frame while the keys are in use, the
    // pointer's colour put away after a key. Kept in AppLook, not copied, so Tasks moves as Files and Mail do.
    readonly property AppLook kit: AppLook { id: kitLook }
    property alias keyboard: kitLook.keyboard
    property alias pointerAway: kitLook.pointerAway
    readonly property color frame: kitLook.frame
    function moved(e) { kitLook.moved(e) }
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

    // The room. Compact (a window a quarter of the screen or less, shell.qml): the sidebar and the pages closer to
    // their edges (Jari, #3881); a bigger window keeps the roomier spacing
    property bool compact: false
    readonly property int pad: compact ? 16 : 24    // the pages' sides (the list's rows and the task's page)
    readonly property int top: compact ? 22 : 30    // the first line's top: the sidebar's name, a page's heading
    readonly property int radius: 10
    readonly property int textSize: 14
    readonly property int titleSize: compact ? 21 : 26     // a page's heading, smaller in a small window (#3881)
}
