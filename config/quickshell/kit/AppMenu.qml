import QtQuick
import Quickshell
import qs

// A small menu that floats at a place in the window, with a search over its rows (Files' Open with): no scrim, the
// window stays as it was around it. open(anchor, items) shows it under the anchor item (above it where the window has
// no room below), inside the window's edges; typing narrows the rows, ↑ ↓ move, ⏎ or a click picks, Esc or a click
// outside closes. picked(item, modifiers) gives the app the row and the keys held with it (⌘⏎: Ctrl or Meta), closed()
// comes out either way and the keys go back where they were.
// items: [{ text, detail, detailTint, aside, keys, icon, glyph, tint, dot, section, line, checked, note, busy }]: detail is quiet text at the row's right ("default"),
// keys the row's shortcut there instead, as caps (KeyCap: "⌘C", "⇧R"; Mail's thread menu, #4296), icon a theme
// icon's name or a file's path (a row without one, or whose icon can't be found, shows glyph, an Icons name, else
// a window's, in tint's colour if given: a project's, as in the sidebar; dot a colour's dot in its place, a calendar's), section a heading shown
// above the first row of it that is left after the search. A setting's row (Tasks' project menu, #3946) names the
// setting, not what a click would do: checked (true or false) draws a switch at its right in that state, and note a quiet
// second line under the text that says what the setting means as it stands. busy turns a spinner in the glyph's place (Tasks' action that runs, #5013).
// aside { glyph, tip } makes the detail a button of its own at the row's right end (Tasks' action: its last output,
// #5138): a click on it or → gives asidePicked(item) in place of picked; detailTint colours the detail (a failure), and
// its glyph is then never faint. line: a thin line above the row, between rows of two kinds (what there is, and what
// adds to it or edits it); it is no row, and isn't drawn where the search leaves nothing above it. The menu knows nothing of what the rows are: the app does.
// Like Tip and AppDatePicker's grid, what shows moves up to the window's content item, so a pane that comes later in
// the tree or a parent that clips can't cover or cut it. Part of the apps' kit (README.md).
Item {
    id: root
    required property QtObject c
    property string title: ""             // a quiet line over the search ("Open report.pdf with")
    property string hint: ""              // a quiet line under the rows ("the default for every PDF")
    property string hintKeys: ""          // its keys before it as caps, the launcher's way ("⌘⏎": [⌘][⏎])
    property string placeholder: "Search"
    // false: no search line, for a short menu of actions (Mail's link menu): the keys still move and pick, typing does nothing
    property bool search: true
    property int menuWidth: 340
    property int rowHeight: 34
    property int offsetX: 24              // the card's left past the anchor's: 0 lines it up with a field (AppSelect)
    property int maxRows: 9               // more scroll
    // function(e): sees each key before the menu, as AppField's; e.accepted = true takes it. A menu without search may
    // move and pick with the app's own letters too (Contacts' Send email: j k, Space, w closes, #4967)
    property var keyFilter: null
    // false: the rows are words alone, with no glyph before them (AppSelect over options without glyphs: Contacts' labels)
    property bool glyphs: true
    // A soft shadow lifts it off the window, no edge (#3875): the rows a little roomier, their rounding smaller
    readonly property int inset: 8        // the card's padding around the rows
    readonly property int rowRadius: 5
    readonly property int lineRoom: 13    // a line's, with the air around it
    signal picked(var item, int modifiers)
    signal asidePicked(var item)
    signal closed()

    property var items: []
    // query → rows put first, whatever the search: what the typed text names that isn't among the items (Tasks' ⌘K:
    // the task whose number is typed, #4143). Called with the text as typed, trimmed; not while it is empty
    property var typed: null
    property bool shown: false
    readonly property var shownItems: {
        const q = root.search ? field.text.trim() : ""
        const w = q.toLowerCase()
        const found = w ? items.filter(i => (i.text || "").toLowerCase().includes(w)) : items
        return q && root.typed ? (root.typed(q) || []).concat(found) : found
    }
    property int current: 0
    onShownItemsChanged: current = 0

    readonly property Item over: Window.window ? Window.window.contentItem : null
    property Item anchorItem: null
    property Item focusBefore: null
    readonly property int edge: 6

    // at: the row the keys start on (AppSelect's pick); none: the first; -1: no row until a key or the pointer picks one
    // (Tasks' actions, where a stray ⏎ would run one, #5013)
    function open(anchor, list, at) {
        items = list
        asideRooms = {}         // after the rows: the same list again makes no new ones, and they say theirs anew
        field.text = ""
        current = at === -1 ? -1 : Math.max(0, Math.min(list.length - 1, at || 0))
        anchorItem = anchor
        focusBefore = Window.activeFocusItem
        place()
        shown = true
        if (current > 0) Qt.callLater(() => rows.positionViewAtIndex(current, ListView.Contain))
        field.forceActiveFocus()
    }
    function close() {
        if (!shown) return
        // The field had the keys: once hidden, the window's content item holds them (not nothing, as after a panel), so
        // they go back where they were unless the app has put them somewhere of its own meanwhile
        const back = focusBefore
        field.focus = false
        Qt.callLater(() => {
            const now = over ? over.Window.activeFocusItem : null
            if (back && (!now || now === over || now === field)) back.forceActiveFocus()
        })
        shown = false
        closed()
    }
    function pick(i, modifiers) {
        const it = shownItems[i]
        if (!it) return
        close()
        picked(it, modifiers)
    }
    // The widest each row's aside has been since the menu opened, by the row's place in items: the app may give the rows
    // anew while it is open, and where a button was before its words grew shorter ("running since 19:20" → "ok, 19:25")
    // a press already on its way mustn't pick the row
    property var asideRooms: ({})
    function keepRoom(i, w) { const at = items.indexOf(shownItems[i]); asideRooms[at] = Math.max(w, asideRooms[at] || 0); return asideRooms[at] }
    function pickAside(i) {
        const it = shownItems[i]
        if (!it || !it.aside) return
        close()
        asidePicked(it)
    }
    // Whether a line goes above the i-th row shown: its own, or that of a row the search took away between it and the
    // one above it, so the two kinds stay apart
    function lined(i) {
        if (i < 1) return false
        return items.slice(items.indexOf(shownItems[i - 1]) + 1, items.indexOf(shownItems[i]) + 1).some(r => r.line)
    }
    // Under the anchor at its left, above it where there's no room below; never past the window's edges. The anchor's
    // place is taken here, before the menu shows, and the card's x and y are bindings on it: placed later
    // (Qt.callLater) the first frame showed the card where it was the last time, then it jumped, when something
    // animated meanwhile (a thread opened by Mail's right click, #4301). The bindings follow the card's height as its
    // rows lay out, in the same frame.
    property point anchorAt: Qt.point(-1, -1)          // the anchor's top left in the window's content item; -1: none
    property real anchorHeight: 0
    function place() {
        if (!over) return
        anchorAt = anchorItem ? anchorItem.mapToItem(over, 0, 0) : Qt.point(-1, -1)
        anchorHeight = anchorItem ? anchorItem.height : 0
    }
    readonly property real cardX: {
        if (!over) return 0
        const x = anchorItem ? anchorAt.x + root.offsetX : (over.width - card.width) / 2
        return Math.max(edge, Math.min(x, over.width - card.width - edge))
    }
    readonly property real cardY: {
        if (!over) return 0
        if (!anchorItem) return Math.max(edge, Math.min(over.height / 3, over.height - card.height - edge))
        const below = anchorAt.y + anchorHeight + 2
        return below + card.height <= over.height - edge ? below
             : Math.max(edge, Math.min(anchorAt.y - card.height - 2, over.height - card.height - edge))
    }
    function move(d) {
        if (!shownItems.length) return
        current = Math.max(0, Math.min(shownItems.length - 1, current + d))
        rows.positionViewAtIndex(current, ListView.Contain)
    }

    Item {
        id: layer
        parent: root.shown && root.over ? root.over : root
        visible: root.shown
        anchors.fill: parent
        z: 1000
        // A click outside closes it, and goes no further: the row under it isn't picked as well (PressGuard, #3934: closed
        // on the press, the release still reached the row; and a click on a row of the menu reached the row under it)
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onClicked: root.close() }
        PressGuard {}

        // It floats over rows of the same colour with no scrim: the kit's floating card, its shadow keeping it apart (#3875)
        AppFloatCard {
            id: card
            c: root.c
            x: root.cardX; y: root.cardY
            width: Math.min(root.menuWidth, (root.over ? root.over.width : root.menuWidth) - 2 * root.edge)
            // Without the search line its place is at opacity 0, which Column passes over with no spacing after it, so
            // the rows start at the inset as they end (taking a spacing off as well left 4 px at the top, #4296)
            height: column.height + 2 * root.inset
            MouseArea { anchors.fill: parent }            // a click between the rows stays in the menu

            Column {
                id: column
                x: root.inset; y: root.inset
                width: parent.width - 2 * root.inset
                spacing: 4
                Text {
                    textFormat: Text.PlainText
                    visible: root.title !== ""
                    width: parent.width
                    leftPadding: 8; topPadding: 4
                    text: root.title; elide: Text.ElideMiddle
                    // The title and the headings in capitals in the theme's colour: apart from the rows at a glance
                    color: root.c.primary; font.family: root.c.font; font.pixelSize: Theme.size.caption
                    font.capitalization: Font.AllUppercase; font.letterSpacing: 0.6
                }
                // Out of sight with search off but still there: the field holds the keys (↑ ↓, ⏎, Esc) either way
                Item {
                    width: parent.width; height: root.search ? 30 : 0
                    opacity: root.search ? 1 : 0
                    Text {
                        id: glass
                        textFormat: Text.PlainText
                        x: 8; anchors.verticalCenter: parent.verticalCenter
                        text: Icons.g("search"); font.family: Icons.family; font.pixelSize: 14; color: root.c.faint
                    }
                    TextInput {
                        id: field
                        anchors.left: glass.right; anchors.leftMargin: 8; anchors.right: parent.right; anchors.rightMargin: 8
                        anchors.verticalCenter: parent.verticalCenter
                        color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.text
                        selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
                        clip: true
                        readOnly: !root.search
                        Text {
                            textFormat: Text.PlainText
                            visible: !field.text
                            width: field.width; elide: Text.ElideRight
                            text: root.placeholder; color: root.c.faint; font: field.font
                        }
                        Keys.onPressed: e => {
                            if (root.keyFilter) { e.accepted = false; root.keyFilter(e); if (e.accepted) return }
                            if (TextKeys.key(e, field)) return
                            const k = e.key
                            if (k === Qt.Key_Down || k === Qt.Key_Tab) root.move(1)
                            else if (k === Qt.Key_Up || k === Qt.Key_Backtab) root.move(-1)
                            else if (k === Qt.Key_PageDown) root.move(root.maxRows - 1)
                            else if (k === Qt.Key_PageUp) root.move(1 - root.maxRows)
                            else if (k === Qt.Key_Return || k === Qt.Key_Enter) { if (!e.isAutoRepeat) root.pick(root.current, e.modifiers) }   // a held ⏎ picks once (#4599)
                            // In a search → goes through the text first
                            else if (k === Qt.Key_Right && !(e.modifiers & ~Qt.KeypadModifier) && field.cursorPosition === field.length
                                     && (root.shownItems[root.current] || {}).aside) { if (!e.isAutoRepeat) root.pickAside(root.current) }
                            else if (k === Qt.Key_Escape) root.close()
                            else return
                            e.accepted = true
                        }
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    visible: !root.shownItems.length
                    width: parent.width; leftPadding: 8; topPadding: 6; bottomPadding: 6
                    text: "Nothing matches"; color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.body
                }
                ListView {
                    id: rows
                    TouchScroll { view: rows }
                    visible: root.shownItems.length > 0
                    width: parent.width
                    height: Math.min(contentHeight, root.maxRows * root.rowHeight + 34     // room for one heading ("Other apps")
                                     + root.shownItems.filter(r => r.line).length * root.lineRoom)
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    model: root.shownItems
                    currentIndex: root.current
                    delegate: Column {
                        id: entry
                        required property var modelData
                        required property int index
                        width: rows.width
                        readonly property bool heading: !!modelData.section
                            && (index === 0 || root.shownItems[index - 1].section !== modelData.section)
                        Item {
                            visible: root.lined(entry.index)
                            width: parent.width; height: root.lineRoom
                            Rectangle { x: 8; width: parent.width - 16; height: 1; anchors.verticalCenter: parent.verticalCenter; color: root.c.divider }
                        }
                        Text {
                            textFormat: Text.PlainText
                            visible: entry.heading
                            height: visible ? (entry.index === 0 ? 22 : 34) : 0      // apart from the rows above it
                            leftPadding: 8; verticalAlignment: Text.AlignBottom; bottomPadding: 3
                            text: entry.modelData.section || ""
                            color: root.c.primary; font.family: root.c.font; font.pixelSize: Theme.size.caption
                            font.capitalization: Font.AllUppercase; font.letterSpacing: 0.6
                        }
                        AppRow {
                            id: row
                            c: root.c
                            width: rows.width
                            readonly property bool switched: entry.modelData.checked !== undefined
                            readonly property bool noted: !!entry.modelData.note
                            height: noted ? root.rowHeight + 16 : root.rowHeight
                            radius: root.rowRadius
                            selected: entry.index === root.current
                            apart: true         // the list's marks behind the menu (Tasks' page, #5107) don't dim its row
                            // the handler's point has the keys held; the tapped event point passed in has none (#4775: ⌘-click lost its ⌘)
                            // One handler for the row and its aside, by where the press began. Beside the button is
                            // neither: a press that just misses it mustn't run the row (a deploy, #5138)
                            TapHandler {
                                id: tap
                                onTapped: {
                                    const x = tap.point.pressPosition.x
                                    if (!aside.visible || x < row.width - root.keepRoom(entry.index, aside.width) - 12) root.pick(entry.index, tap.point.modifiers)
                                    else if (x >= aside.x) root.pickAside(entry.index)
                                }
                            }
                            Image {
                                id: icon
                                x: 8; anchors.verticalCenter: parent.verticalCenter
                                width: 18; height: 18; sourceSize: Qt.size(36, 36)
                                readonly property string name: entry.modelData.icon || ""
                                source: !name ? "" : name.startsWith("/") ? "file://" + name : Quickshell.iconPath(name, true)
                                visible: status === Image.Ready
                            }
                            Rectangle {
                                id: dot
                                visible: !icon.visible && !!entry.modelData.dot
                                x: 12; anchors.verticalCenter: parent.verticalCenter
                                width: 9; height: 9; radius: 4.5
                                color: entry.modelData.dot || "transparent"
                            }
                            Text {
                                textFormat: Text.PlainText
                                x: 8; anchors.verticalCenter: parent.verticalCenter
                                visible: !icon.visible && !dot.visible && root.glyphs && !entry.modelData.busy
                                text: Icons.g(entry.modelData.glyph || "app-window"); font.family: Icons.family; font.pixelSize: 16
                                color: entry.modelData.tint || root.c.dim
                            }
                            Spinner {
                                x: 5; anchors.verticalCenter: parent.verticalCenter      // its 22 px over the glyph's place
                                c: root.c; glyphSize: 16; glyphColor: entry.modelData.tint || root.c.dim
                                running: !!entry.modelData.busy; minimum: 0
                            }
                            readonly property bool keyed: !!entry.modelData.keys
                            // What stands at the row's right: the text's room ends before it
                            readonly property Item side: switched ? toggle : keyed ? caps : aside.visible ? aside : detail
                            KeyCap {
                                id: caps
                                visible: row.keyed && !row.switched
                                anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                                c: root.c; keys: entry.modelData.keys || ""; capSize: 18
                            }
                            Text {
                                id: detail
                                z: 1                // over its button's ground (aside)
                                textFormat: Text.PlainText
                                visible: !row.switched && !row.keyed
                                anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                                text: entry.modelData.detail || ""
                                color: entry.modelData.detailTint || (aside.visible && aside.near ? root.c.dim : root.c.faint)
                                font.family: root.c.font; font.pixelSize: Theme.size.small
                            }
                            // The detail as a button: as tall as the row and out to its edge to press, its ground inset
                            Item {
                                id: aside
                                readonly property var given: entry.modelData.aside || null
                                readonly property bool near: row.hovered || row.selected
                                readonly property bool over: asideHover.hovered && row.hovered
                                visible: !!given && !row.switched && !row.keyed
                                anchors.right: parent.right
                                width: detail.width + 40; height: parent.height
                                function keep() { if (given) root.keepRoom(entry.index, width) }
                                onWidthChanged: keep()
                                Component.onCompleted: keep()
                                Connections { target: root; function onAsideRoomsChanged() { aside.keep() } }
                                HoverHandler { id: asideHover }
                                Rectangle {
                                    anchors.fill: parent; anchors.topMargin: 4; anchors.bottomMargin: 4; anchors.rightMargin: 4
                                    radius: root.rowRadius
                                    visible: aside.near
                                    color: aside.over ? root.c.codeBlock : root.c.raised
                                    border.width: 1; border.color: root.c.line
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    x: 10; anchors.verticalCenter: parent.verticalCenter
                                    text: aside.given ? Icons.g(aside.given.glyph) : ""; font.family: Icons.family; font.pixelSize: 14
                                    color: entry.modelData.detailTint || (aside.over ? root.c.text : aside.near ? root.c.dim : root.c.faint)
                                }
                                Tip {
                                    c: root.c
                                    x: parent.width - width; y: parent.height + 4
                                    text: aside.given ? aside.given.tip || "" : ""; keys: "→"
                                    hovered: aside.over
                                }
                            }
                            // A setting's state, as a switch: on is the accent's, its knob to the right
                            Rectangle {
                                id: toggle
                                visible: row.switched
                                readonly property bool on: entry.modelData.checked === true
                                anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                                width: 30; height: 18; radius: 9
                                color: on ? root.c.primary : root.c.raised
                                border.width: on ? 0 : 1; border.color: root.c.divider
                                Rectangle {
                                    width: 12; height: 12; radius: 6
                                    anchors.verticalCenter: parent.verticalCenter
                                    x: toggle.on ? parent.width - width - 3 : 3
                                    color: toggle.on ? root.c.solid : root.c.dim
                                }
                            }
                            Column {
                                x: root.glyphs ? 36 : 10; anchors.verticalCenter: parent.verticalCenter
                                width: row.side.x - x - 8
                                spacing: 1
                                Text {
                                    textFormat: Text.PlainText
                                    width: parent.width
                                    text: entry.modelData.text || ""; elide: Text.ElideRight
                                    color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.text
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    visible: row.noted
                                    width: parent.width
                                    text: entry.modelData.note || ""; elide: Text.ElideRight
                                    color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.caption
                                }
                            }
                        }
                    }
                }
                Item {
                    visible: root.hint !== "" || root.hintKeys !== ""
                    width: parent.width; height: 26
                    KeyCap {
                        id: hintCaps
                        x: 8; anchors.verticalCenter: parent.verticalCenter
                        visible: root.hintKeys !== ""
                        c: root.c; keys: root.hintKeys; capSize: 18
                    }
                    Text {
                        textFormat: Text.PlainText
                        anchors.left: hintCaps.visible ? hintCaps.right : parent.left
                        anchors.leftMargin: 8; anchors.right: parent.right; anchors.rightMargin: 8
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.hint; elide: Text.ElideRight
                        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.caption
                    }
                }
            }
        }
    }
}
