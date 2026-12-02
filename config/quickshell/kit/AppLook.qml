import QtQuick
import qs

// The look of Nightdrive's apps, in one place: the desktop's theme (Theme.qml, linked from Nightdrive's shell), with the
// terminal's background and opacity behind the window, and a few shades derived from it for lines and quiet text. An app
// makes one (`AppLook { id: c }`) and hands it to the kit's parts as `c`. Its values are Tasks' (#3885: Tasks shows
// where the kit goes, and its look comes here part by part for every app).
QtObject {
    readonly property color bg: Theme.launcherBg
    readonly property color solid: Qt.rgba(bg.r, bg.g, bg.b, 1)
    readonly property color raised: Qt.lighter(solid, 1.35)     // a sidebar, a card, a message field: a step up
    readonly property color line: Qt.lighter(solid, 1.6)
    // A code block's background in Claude's replies (ClaudeReply), a shade over raised. Not named code: Markdown.js takes
    // c.code as an opt-in to boxed code blocks, which a note (Notes, Inbox) doesn't have; Tasks' Look opts in with it (#4138)
    readonly property color codeBlock: Qt.lighter(solid, 1.5)
    readonly property color divider: Qt.rgba(line.r, line.g, line.b, 0.55)   // the lines between the panes, quieter
    // Under the pointer: the selected row's colour, fainter, so a row you point at never looks picked
    readonly property color hover: Qt.rgba(sel.r, sel.g, sel.b, 0.45)
    // A row marked for what the keys do next (AppRow's checked: Files' marked files): a bar in the theme's colour, so a
    // range of them reads at a glance, unlike a tick alone
    readonly property color checked: Qt.rgba(primary.r, primary.g, primary.b, 0.32)
    // The picked one of them: stronger, as the plain selection colour (sel) looked fainter than its checked neighbours
    readonly property color checkedPicked: Qt.rgba(primary.r, primary.g, primary.b, 0.45)
    // The picked row where the keys are (active), framed only while the keys are in use (AppPointer.qml)
    property bool keyboard: false
    // Any key but a lone modifier puts the pointer's hover colour away (AppRow), as a Mac does, till the mouse moves
    // (AppPointer.qml). Not only the arrows: d or a in Mail moves the list under a resting pointer as well, and a list of
    // such keys per app would never be whole. ⌘ alone stays out, as ⌘ + a click is still the pointer's.
    property bool pointerAway: false
    // From the apps' key handlers: only the keys that move in the window (Tab, the arrows, the shared h j k l, gg ⇧G, Home
    // End: #4124) show the frame. Any key did, so ⌘ alone or ⌘C over a message's selected text framed a list row, as if
    // the keys had gone there. h l count since they move between the list and the sidebar in every app.
    function moved(e) {
        const k = e.key
        if (k !== Qt.Key_Shift && k !== Qt.Key_Control && k !== Qt.Key_Meta && k !== Qt.Key_Alt && k !== Qt.Key_AltGr
            && k !== Qt.Key_Super_L && k !== Qt.Key_Super_R && k !== Qt.Key_Hyper_L && k !== Qt.Key_Hyper_R)
            pointerAway = true
        if (k === Qt.Key_Tab || k === Qt.Key_Backtab || k === Qt.Key_Up || k === Qt.Key_Down || k === Qt.Key_Left
            || k === Qt.Key_Right || k === Qt.Key_Home || k === Qt.Key_End
            || (k === Qt.Key_J || k === Qt.Key_K || k === Qt.Key_H || k === Qt.Key_L || k === Qt.Key_G)
               && !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)))
            keyboard = true
    }
    readonly property color frame: keyboard ? Qt.rgba(primary.r, primary.g, primary.b, 0.5) : "transparent"
    readonly property color sel: Theme.sel
    // Selected text (AppText, the fields): sel is a row's colour, barely off the background, and on a tinted bubble or a
    // card it vanished (#4001). The theme's colour half mixed into the window's, solid so it reads the same on any
    // surface, with white text over it.
    readonly property color textSel: Qt.tint(solid, Qt.rgba(primary.r, primary.g, primary.b, 0.45))
    readonly property color textSelText: title
    readonly property color text: Theme.text
    readonly property color body: Qt.lighter(text, 1.06)        // long text to read (a message), a touch brighter
    readonly property color dim: Theme.dim
    readonly property color faint: Qt.darker(dim, 1.4)
    readonly property color accent: Theme.accent
    readonly property color primary: Theme.primary
    readonly property color title: Theme.title
    readonly property color danger: Theme.danger
    readonly property color warning: Theme.warning
    readonly property color ok: Theme.ok
    // Behind a panel over the window (settings, a question, the key sheet): the menus' background, dimmed
    readonly property color scrim: Qt.rgba(Theme.bg.r, Theme.bg.g, Theme.bg.b, 0.7)
    readonly property string font: Theme.font
    readonly property string mono: Theme.mono           // Nightdrive's own monospace, for code, paths and commands
    readonly property real fontScale: Theme.fontScale   // for sizes given in JS (Markdown.js' headings)
    // Text sizes and weights come by role from Theme.size and Theme.weight (Theme.qml), not as numbers, so the apps read
    // alike and follow the font's scale (another font than Inter: #3861)

    // The room. Compact (the app binds it, e.g. a window under 900 px: a quarter of the screen): the sidebar and the
    // pages closer to their edges, a smaller heading; a bigger window keeps the roomier spacing
    property bool compact: false
    readonly property int pad: compact ? 16 : 24        // a page's sides
    readonly property int top: compact ? 22 : 30        // the first line's top: the sidebar's name, a page's heading
    readonly property int radius: 10                    // a row's, a card's corners
    // A list beside the sidebar (Inbox's messages, Mail's threads, Notes' notes) has its rows as far from its sides as
    // the sidebar's rows (AppNavRow's inset), and their text as far in from the row's edge as theirs, so the two panes
    // read as one (#4147). The search over the list starts where the rows' text does: inset + rowPad.
    readonly property int inset: compact ? 8 : 14
    readonly property int rowPad: 14
    readonly property int textSize: Theme.size.text
    readonly property int titleSize: compact ? Theme.size.titleCompact : Theme.size.title  // a page's heading
}
