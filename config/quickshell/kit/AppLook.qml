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
    // The user's own message in a conversation: Claude's threads (ClaudeSaid) and Chat's bubbles, one colour (#5666)
    readonly property color ownBubble: Qt.rgba(primary.r, primary.g, primary.b, 0.16)
    readonly property color divider: Qt.rgba(line.r, line.g, line.b, 0.55)   // the lines between the panes, quieter
    // Under the pointer: the selected row's colour, fainter, so a row you point at never looks picked
    readonly property color hover: Qt.rgba(sel.r, sel.g, sel.b, 0.45)
    // A row marked for what the keys do next (AppRow's checked: Files' marked files): a bar in the theme's colour, so a
    // range of them reads at a glance, unlike a tick alone
    readonly property color checked: Qt.rgba(primary.r, primary.g, primary.b, 0.32)
    // The picked one of them: stronger, as the plain selection colour (sel) looked fainter than its checked neighbours
    readonly property color checkedPicked: Qt.rgba(primary.r, primary.g, primary.b, 0.45)
    // While some rows are marked, the keys' row that isn't (one a Ctrl-click just unmarked) is only outlined in this:
    // filled with sel it read as marked beside them (#4949). A frame, as the keys' row already has one, not a fill.
    // Only while the keys are in use (keyboard), as the web's :focus-visible: after marking with the mouse and a click
    // elsewhere, an outlined row with nothing filled read as one more mark, or a stray one (#4957)
    readonly property color cursorLine: Qt.rgba(primary.r, primary.g, primary.b, 0.6)
    // How many checked AppRows are made just now (each counts itself in and out): over 0, the window is marking rows.
    // One count for the window, not per list: an app marks in one list at a time, and a row the list hasn't made (far
    // off in a long list) can't count, which only gives the cursor its plain fill while no mark is in sight
    property int checkedRows: 0
    readonly property bool marking: checkedRows > 0
    function countChecked(d) { checkedRows = Math.max(0, checkedRows + d) }
    // A row's ground (AppRow, and a ground of an app's own, as Files' grid tile), in one place: checked has the bar,
    // the keys' row its fill, or only cursorLine while others are checked; marked is the keys' place in a list they
    // aren't in, hovered the pointer's row. frame: the keys' 2 px frame is on (selected and the list active)
    // apart: the row's list never has marks (AppMenu's, #5107), so the window's marks elsewhere don't change it: a menu
    // opened over a list with marks had no row lit, and its ↑ ↓ seemed to do nothing
    function rowFill(isChecked, selected, marked, hovered, apart) {
        if (isChecked) return selected ? checkedPicked : checked
        if ((selected || marked) && marking && !apart) return hovered ? hover : "transparent"
        return selected ? sel : marked || hovered ? hover : "transparent"
    }
    function rowFramed(selected, active) { return selected && active && keyboard }
    function rowLine(isChecked, selected, marked, active, apart) {
        if (rowFramed(selected, active)) return frame
        return (selected || marked) && !isChecked && marking && !apart && keyboard ? cursorLine : "transparent"
    }
    // The keys are in use: the picked row's frame and the cursor's outline show (AppPointer.qml). A key that moves
    // (moved) turns it on; the pointer moving (track) or pressed anywhere in the window (pressed) turns it off
    property bool keyboard: false
    // A press of the pointer in the window (AppPointer's), even one that didn't move it: a click after j on the row
    // under a resting mouse is the mouse's use as much as a move is (#4957)
    function pressed() {
        keyboard = false
        pointerAway = false
    }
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
        else return
        if (k === Qt.Key_Tab || k === Qt.Key_Backtab || k === Qt.Key_Up || k === Qt.Key_Down || k === Qt.Key_Left
            || k === Qt.Key_Right || k === Qt.Key_Home || k === Qt.Key_End
            || (k === Qt.Key_J || k === Qt.Key_K || k === Qt.Key_H || k === Qt.Key_L || k === Qt.Key_G)
               && !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)))
            keyboard = true
        // Any other key (gg, d, ⇧↓) picks or moves rows itself, so a row pointed at before it is no longer
        // the latest place for ↓ ↑ j k to go on from (stepFrom)
        const step = k === Qt.Key_Up || k === Qt.Key_Down || k === Qt.Key_J || k === Qt.Key_K
        if (!(step && !(e.modifiers & (Qt.ShiftModifier | Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier))))
            pointedRow = null
    }

    // ↓ ↑ j k pick the row the pointer last moved onto, if it moved there after the list's own pick, as the place
    // the user is looking at (#4155): a list scrolled with the mouse kept going on from its pick, out of sight, or from
    // the top. The latest wins: the pointer moving onto a row (AppRow) sets it, the next key that moves takes it away.
    // A list scrolling under a still pointer isn't a move (track), and drops it, as that row isn't the one pointed at.
    readonly property int still: 3          // px the pointer may stray: a nudged desk isn't the mouse put to use
    property point pointerScene: Qt.point(-1, -1)
    property real pointerMovedAt: 0
    property Item pointedRow: null          // the AppRow, not its index: rows coming in above it keep it right
    // The pointer at p (a scene position): a real move hides the keys' frame and brings the hover colour back
    // (AppPointer.qml). Both AppPointer and AppRow call it, whichever hears the event first, so it says whether the
    // pointer moved just now rather than in this call.
    function track(p) {
        if (Math.abs(p.x - pointerScene.x) > still || Math.abs(p.y - pointerScene.y) > still) {
            pointerScene = p
            pointerMovedAt = Date.now()
            keyboard = false
            pointerAway = false
        }
        return Date.now() - pointerMovedAt < 150
    }
    // The pointer over row (an AppRow, an AppNavRow) at p: the pointed row if it moved there, none if the list scrolled
    // another row under it
    function hoverRow(row, p) {
        if (track(p)) pointedRow = row
        else if (pointedRow !== row) pointedRow = null
    }
    // The row to go to from current (the list's pick, -1 for none) by d (±1, a grid's ±columns) in view (a ListView or
    // GridView), not clamped: the row pointed at itself if the pointer moved there last (the keys take up the row under
    // the mouse; from it on when it is already the pick, as after a click), else from current, else the top row in sight
    // (d's own row: the list isn't sent back to its start). Taking it uses the pointed row up.
    function stepFrom(view, current, d) {
        const r = pointedRow
        pointedRow = null
        const i = r && view ? rowIndex(view, r) : -1
        if (i >= 0) return i === current ? i + d : i
        if (current >= 0 || !view) return current + d
        return topRow(view)
    }
    // A row's index in view: its middle in the view's content, -1 when it isn't one of view's (another list's row)
    function rowIndex(view, row) {
        if (!row.visible || !view.contentItem) return -1
        let p = row
        while (p && p !== view) p = p.parent
        if (!p) return -1
        const m = row.mapToItem(view.contentItem, row.width / 2, row.height / 2)
        return view.indexAt(m.x, m.y)
    }
    // The first row whole in sight; a row cut at the top only if nothing else is
    function topRow(view) {
        let first = -1
        for (let y = 1; y < view.height; y += 4) {
            const i = view.indexAt(view.contentX + 4, view.contentY + y)
            if (i < 0) continue
            if (first < 0) first = i
            const it = view.itemAtIndex(i)
            if (!it || it.y >= view.contentY - 1) return i
        }
        return Math.max(first, 0)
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
    // **bold** in Markdown (Markdown.js, LiveMarkdown.js): DemiBold, not rich text's <b> (Bold), which in a reply full
    // of task numbers and leads read too heavy beside Inter's regular (#4190); the headings' weight, so still apart
    readonly property int strong: Theme.weight.demibold
    // Text sizes and weights come by role from Theme.size and Theme.weight (Theme.qml), not as numbers, so the apps read
    // alike and follow the font's scale (another font than Inter: #3861)

    // The room. Compact (the app binds it, e.g. a window under 900 px: a quarter of the screen): the sidebar and the
    // pages closer to their edges, a smaller heading; a bigger window keeps the roomier spacing
    property bool compact: false
    readonly property int pad: compact ? 16 : 24        // a page's sides
    readonly property int top: compact ? 22 : 30        // the first line's top: the sidebar's name, a page's heading
    // The lines the apps' panes share (#3977, Tasks'): the sidebar's logo's top (AppTitle at logoSize), the top of a
    // search or a 36 px bar beside it, their middles level, and the first rows' top. The rows are where they stood
    // under a logo of 17 px (Jari: only the logo moved), so it is that one's height that counts
    // The logo, one size and one place in every app (#5898: apps set their own 19 over the kit's 17, and new ones forgot
    // to). AppSidebar and AppTitle take them from here; logo_test.py fails on an app that sets its own
    readonly property int logoSize: 19
    readonly property int logoLeft: compact ? 24 : 28
    readonly property int logoTop: compact ? 20 : 26
    readonly property int barTop: logoTop - 5
    readonly property int rowsTop: logoTop + 2 + Math.ceil(name17.height) + (compact ? 18 : 28)
    readonly property FontMetrics name17: FontMetrics { font.family: Theme.mono; font.pixelSize: 17; font.weight: Font.Bold }
    readonly property int radius: 10                    // a row's, a card's corners
    // A list beside the sidebar (Inbox's messages, Mail's threads, Notes' notes) has its rows as far from its sides as
    // the sidebar's rows (AppNavRow's inset), and their text as far in from the row's edge as theirs, so the two panes
    // read as one (#4147). The search over the list starts where the rows' text does: inset + rowPad.
    readonly property int inset: compact ? 8 : 14
    readonly property int rowPad: 14
    // A list whose rows have the unread dot in their left room (Mail's, Inbox's) has its text this much further in, so
    // the dot has a column of its own, as far from the row's edge as from the text (#4404); its search moves with it
    readonly property int dotPad: 6
    readonly property real dotX: -(rowPad + dotPad + 6) / 2     // the dot's x from the text's left edge (6 px wide)
    readonly property int textSize: Theme.size.text
    readonly property int titleSize: compact ? Theme.size.titleCompact : Theme.size.title  // a page's heading
}
