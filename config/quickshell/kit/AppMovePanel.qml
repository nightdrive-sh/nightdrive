import QtQuick
import qs
import qs.kit

// m: things into a folder (Notes' notes, Photos' photos). The folders under a field: typing narrows them, ↑ ↓ pick one, ⏎
// moves there; a name no folder has is offered as a new one. Esc or a click outside: nothing moves. Move (⏎) and
// Cancel (Esc) under the list are the same answers for the pointer.
//
// The app has a MovePanel of its own over this, which says what is moved and where it can go:
//   rows(typed)   the folders to show for the text typed, in lower case ("" all): [{ path, label, glyph, depth, note, here }],
//                 depth indents, note is a faint word at the end, here is where they are already: not where the
//                 highlight starts
//   taken(typed)  whether a folder has that name already, so it isn't offered as a new one
// begin(then) opens it; then gets the row picked, a new folder's { path, made: true }. closed() comes either way.
AppPanel {
    id: root
    property string heading
    property var rows: typed => []
    property var taken: typed => false
    property var done: null
    property int current: 0
    property var chosen: null           // the option at current, and what was typed then
    property string typedThen
    visible: done !== null
    cardWidth: 440
    onOutsideTapped: answer(null)
    signal closed()

    function begin(then) {
        done = then
        field.text = ""
        pick(first())
        field.input.forceActiveFocus()
    }
    function answer(option) {
        const d = done
        done = null
        if (option && d) d(option)
        closed()
    }
    function pick(i) { current = i; chosen = options[i] || null; typedThen = typed }

    readonly property string typed: field.text.trim().replace(/^\/+|\/+$/g, "")
    readonly property var options: {
        const t = typed.toLowerCase(), shown = rows(t)
        return typed && !taken(t) ? shown.concat([{ path: typed, label: "New folder “" + typed + "”", glyph: "folder-plus", made: true }]) : shown
    }
    // Typed: the folder of that name, else the first
    function first() {
        const t = typed.toLowerCase()
        return Math.max(0, options.findIndex(o => t ? !o.made && o.path.toLowerCase() === t : !o.here))
    }
    // The folders changed under it: the same one as before, and none if it has gone, so that ⏎ never moves to one that
    // wasn't picked
    onOptionsChanged: {
        const same = chosen !== null && typed === typedThen
        const at = same ? options.findIndex(o => o.path === chosen.path) : first()
        if (at < 0) current = -1; else pick(at)
    }

    AppField {
        id: field
        c: root.c
        width: parent.width
        label: root.heading
        hint: "type to find, or a new name"
        keyFilter: e => {
            if (e.key === Qt.Key_Down) root.pick(Math.min(root.options.length - 1, root.current + 1))
            else if (e.key === Qt.Key_Up) root.pick(Math.max(0, root.current - 1))
            else return
            e.accepted = true
        }
        onAccepted: if (root.options[root.current]) root.answer(root.options[root.current])
        onEscaped: root.answer(null)
    }
    ListView {
        id: list
        TouchScroll { view: list }
        width: parent.width
        height: Math.min(contentHeight, 36 * 7)
        clip: true
        spacing: 2
        model: root.options
        currentIndex: root.current
        onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
        boundsBehavior: Flickable.StopAtBounds
        delegate: AppRow {
            id: row
            required property var modelData
            required property int index
            width: list.width
            implicitHeight: 34
            c: root.c
            selected: index === root.current
            active: true
            TapHandler { onTapped: root.answer(row.modelData) }
            Text {
                id: glyph
                x: 12 + 14 * (row.modelData.depth || 0)
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                text: Icons.g(row.modelData.glyph)
                font.family: Icons.family; font.pixelSize: 14
                color: row.selected ? root.c.accent : root.c.dim
            }
            Text {
                anchors.left: glyph.right; anchors.leftMargin: 10
                anchors.right: note.left; anchors.rightMargin: note.text ? 8 : 0
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                elide: Text.ElideMiddle
                text: row.modelData.label
                font.family: root.c.font; font.pixelSize: Theme.size.body
                color: row.selected ? root.c.title : root.c.text
            }
            Text {
                id: note
                anchors.right: parent.right; anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                text: row.modelData.note || ""
                font.family: root.c.font; font.pixelSize: Theme.size.small
                color: root.c.faint
            }
        }
    }
    Row {
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            glyph: "folder-input"; label: "Move"; cap: "⏎"
            opacity: root.options[root.current] ? 1 : 0.4
            onClicked: if (root.options[root.current]) root.answer(root.options[root.current])
        }
        AppButton { c: root.c; large: true; quiet: true; panelAnswer: true; label: "Cancel"; cap: "Esc"; onClicked: root.answer(null) }
    }
}
