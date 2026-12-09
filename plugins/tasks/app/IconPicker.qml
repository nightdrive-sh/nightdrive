import QtQuick
import Quickshell.Io
import qs
import qs.kit
import "IconSearch.js" as IconSearch

// Any Lucide icon of the font (#4814): a search field over a grid of all ~1900, the suggested ones first. The words a
// search looks in (icon-words.json, built by fonts/build-icon-words.py) are read the first time the picker is shown,
// not when the window starts. The grid is a GridView, so only the rows in sight are drawn.
// Keys: typing goes to the field, ↓ into the grid, where the arrows and h j k l move; ↑ on its top row back to the
// field, a letter other than those back to the field with it. ⏎ and Esc are the panel's (accepted, escaped); ↑ in
// the field and Tab go on to it too (up, and the panel's own Keys). Its own part, so another app can use it later.
Column {
    id: root
    required property QtObject c
    property var suggested: []          // the names offered first (look.py's ICONS)
    property string icon: ""            // the chosen one: marked in the grid, by its glyph, so an old alias counts
    property color tint: c.accent       // the chosen one's colour
    property int rows: 5
    signal picked(string name)          // a click, or the keys moved onto it
    signal accepted()
    signal escaped()
    signal up()
    spacing: 10

    property var all: []                // IconSearch.entries, once the words are read
    property var shown: []              // the names the search lets through
    property string pointed: ""         // the icon under the pointer, named in the line under the grid
    readonly property bool inGrid: grid.activeFocus

    // Read once, on the first show: the file is ~165 kB, the window's other panels never need it
    FileView {
        id: words
        blockLoading: true
        printErrors: false
    }
    function load() {
        if (all.length) return
        words.path = decodeURIComponent(String(Qt.resolvedUrl("icon-words.json")).replace(/^file:\/\//, ""))
        let data = null
        try { data = JSON.parse(words.text()) } catch (e) {}
        // Without the file (a copy without the repo's data) the suggested ones are still there to pick
        all = IconSearch.entries(data || { icons: suggested.map(n => [n, ""]) }, suggested)
    }
    // Ready for a new opening: the words read, the search empty, the grid at the chosen icon
    function reset() {
        load()
        field.text = ""
        search()
        const at = indexOf(icon)
        grid.currentIndex = Math.max(0, at)
        grid.positionViewAtIndex(Math.max(0, at), GridView.Contain)
    }
    function search() {
        shown = IconSearch.filter(all, field.text)
        grid.currentIndex = 0
        grid.positionViewAtBeginning()
    }
    function indexOf(name) {
        const code = Icons.map[name || "folder"]
        return shown.findIndex(n => Icons.map[n] === code)
    }
    function focusField() { field.forceActiveFocus() }
    function focusGrid() {
        if (!shown.length) return
        grid.forceActiveFocus()
        root.picked(shown[grid.currentIndex])
    }
    // A character to type, not a key with ⌘ ⌃ ⌥ or one without text (Tab, an arrow)
    function printable(e) {
        return e.text.length === 1 && e.text.charCodeAt(0) > 32 && e.text.charCodeAt(0) !== 127
            && !(e.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
    }
    // A key typed elsewhere (the colours, the grid) goes on in the field
    function type(text) {
        field.forceActiveFocus()
        field.text += text
        field.cursorPosition = field.text.length
        search()
    }

    Rectangle {
        width: parent.width; height: 38; radius: 8
        color: "transparent"
        border.width: field.activeFocus ? 2 : 1
        border.color: field.activeFocus ? root.c.primary : root.c.line
        AppSearchField {
            id: field
            c: root.c
            anchors { fill: parent; leftMargin: 12; rightMargin: 12 }
            placeholder: "Search icons"
            onEdited: root.search()
            onReturnPressed: root.accepted()
            onEscapePressed: root.escaped()
            onDownPressed: root.focusGrid()
            // ↑ leaves for the part above; a held ⏎'s repeats (the one that opened the panel from a menu) do nothing (#4599)
            keyFilter: e => {
                if (e.key === Qt.Key_Up) { root.up(); e.accepted = true }
                else if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && e.isAutoRepeat) e.accepted = true
            }
        }
    }

    GridView {
        id: grid
        width: parent.width
        height: root.rows * cellHeight
        readonly property int size: 44
        readonly property int perRow: Math.max(1, Math.floor(width / size))
        cellWidth: Math.floor(width / perRow); cellHeight: size
        clip: true
        model: root.shown
        boundsBehavior: Flickable.StopAtBounds
        keyNavigationEnabled: false         // the keys below: they also pick, and ↑ on the top row leaves
        highlightFollowsCurrentItem: false
        reuseItems: true
        TouchScroll { view: grid }

        Keys.onPressed: e => {
            const k = e.key, n = root.shown.length, per = grid.perRow, at = grid.currentIndex
            let to = at
            if (k === Qt.Key_Left || k === Qt.Key_H) to = Math.max(0, at - 1)
            else if (k === Qt.Key_Right || k === Qt.Key_L) to = Math.min(n - 1, at + 1)
            else if (k === Qt.Key_Down || k === Qt.Key_J) to = Math.min(n - 1, at + per)
            else if (k === Qt.Key_Up || k === Qt.Key_K) { if (at < per) { root.focusField(); e.accepted = true; return } to = at - per }
            else if (k === Qt.Key_Return || k === Qt.Key_Enter) { if (!e.isAutoRepeat) root.accepted(); e.accepted = true; return }
            else if (k === Qt.Key_Escape) { root.escaped(); e.accepted = true; return }
            else if (k === Qt.Key_Backspace) { root.focusField(); field.text = field.text.slice(0, -1); root.search(); e.accepted = true; return }
            else if (root.printable(e)) {
                root.type(e.text); e.accepted = true; return
            } else { e.accepted = false; return }        // Tab and the rest: the panel's
            e.accepted = true
            if (to === at) return
            grid.currentIndex = to
            grid.positionViewAtIndex(to, GridView.Contain)
            root.picked(root.shown[to])
        }

        delegate: Rectangle {
            id: ic
            required property string modelData
            required property int index
            readonly property bool chosen: Icons.map[modelData] === Icons.map[root.icon || "folder"]
            width: grid.cellWidth - 4; height: grid.cellHeight - 4; radius: 8
            color: ic.chosen ? root.c.sel : icHover.hovered ? root.c.hover : "transparent"
            border.width: grid.activeFocus && ic.index === grid.currentIndex ? 2 : 0
            border.color: root.c.primary
            Text {
                anchors.centerIn: parent
                text: Icons.g(ic.modelData)
                font.family: Icons.familyLight; font.pixelSize: 20
                color: ic.chosen ? root.tint : root.c.text
            }
            HoverHandler {
                id: icHover
                cursorShape: Qt.PointingHandCursor
                onHoveredChanged: if (hovered) root.pointed = ic.modelData; else if (root.pointed === ic.modelData) root.pointed = ""
            }
            TapHandler {
                onTapped: { grid.currentIndex = ic.index; grid.forceActiveFocus(); root.picked(ic.modelData) }
                onDoubleTapped: root.accepted()
            }
            Tip { c: root.c; text: ic.modelData; hovered: icHover.hovered; y: -height - 6 }
        }

        Text {
            visible: root.shown.length === 0 && root.all.length > 0
            anchors.centerIn: parent
            width: parent.width - 24
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: "No icon matches “" + field.text.trim() + "”"
            font.family: root.c.font; font.pixelSize: Theme.size.text
            color: root.c.dim
        }
    }

    // The name of the icon the keys are on, or the one under the pointer, and how many there are
    Item {
        width: parent.width; height: hintName.implicitHeight
        Text {
            id: hintName
            anchors.left: parent.left
            width: parent.width - count.implicitWidth - 12
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: root.pointed || (root.inGrid && root.shown.length ? root.shown[grid.currentIndex] : "")
            font.family: root.c.font; font.pixelSize: Theme.size.small
            color: root.c.text
        }
        Text {
            id: count
            anchors.right: parent.right
            text: root.shown.length === 1 ? "1 icon" : root.shown.length + " icons"
            font.family: root.c.font; font.pixelSize: Theme.size.small
            color: root.c.faint
        }
    }
}
