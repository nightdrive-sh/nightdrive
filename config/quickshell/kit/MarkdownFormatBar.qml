import QtQuick
import QtQuick.Effects
import qs
import qs.kit

// A small bar that floats over the text selected in the Markdown editor (MarkdownEditor.qml): heading, bold, italic, code, link, and
// a list, numbered list, task list or quote over the lines. Each button types the Markdown one would type (MarkdownHelp's
// format(), its rules ListEdit.js's), so the note stays the plain file it is, and ⌘Z takes each press back whole. The
// keys do the same for bold, italic and links (⌘B ⌘I ⌘K); the bar is for the rest, and for finding them at all.
//
// It shows once the selection has stayed put a moment (settle), so a drag over the text doesn't drag it along, and
// goes when the selection does (a key typed over it, a click elsewhere). A press keeps the selection on the same text,
// and the bar where it is, so H again makes the heading smaller and a list goes off with a second press.
// It sits over the editor, not in its scrolling text: a click on it goes no further (PressGuard), so it neither moves
// the cursor nor ends the selection under it.
Item {
    id: root
    required property QtObject c
    required property TextEdit area
    required property Flickable flick
    required property QtObject help

    readonly property int settleDelay: 250     // ms the selection stays put before the bar shows
    readonly property int gap: 8               // between the bar and the selected line
    readonly property int edge: 6              // kept this far inside the editor
    // false: over or under the selection though that is out of the editor (MarkdownEditor's fit: it is only as tall
    // as its text, and a one-line note has no room for the bar inside it)
    property bool bounded: true

    readonly property bool selected: area.activeFocus && area.selectionStart !== area.selectionEnd
    property bool settled: false
    visible: selected && settled
    width: bar.width; height: bar.height

    Timer { id: settle; interval: root.settleDelay; onTriggered: root.settled = true }
    Connections {
        target: root.area
        function onSelectionStartChanged() { root.moved() }
        function onSelectionEndChanged() { root.moved() }
    }
    property bool acting: false
    function moved() { if (acting) return; settled = false; settle.restart() }

    function act(kind) {
        acting = true
        help.format(kind)
        acting = false
        settled = true
    }

    // The selection's first and last lines, in the editor's place: positionToRectangle is a function, so the binding
    // names what moves them (the text, the selection, the width, the scrolling)
    readonly property var place: {
        area.text; area.width; flick.contentY
        const a = area.positionToRectangle(area.selectionStart)
        const b = area.positionToRectangle(area.selectionEnd)
        const top = area.mapToItem(root.parent, 0, 0)
        return { x1: top.x + a.x, y1: top.y + a.y, x2: top.x + b.x, y2: top.y + b.y + b.height, one: a.y === b.y }
    }
    // Over the selection, centred on it when it is on one line, else over its start; under it when there is no room
    // above (the selection at the top of the view)
    x: {
        const p = place
        const mid = p.one ? (p.x1 + p.x2) / 2 : p.x1 + width / 2 - 20
        return Math.max(edge, Math.min(mid - width / 2, parent.width - width - edge))
    }
    y: {
        const p = place
        const above = p.y1 - height - gap
        const y = above >= edge ? above : p.y2 + gap
        if (!bounded) return p.y1 - height - gap
        return Math.max(edge, Math.min(y, parent.height - height - edge))
    }

    readonly property var buttons: [
        { kind: "heading", glyph: "heading", tip: "Heading: again for a smaller one, then none" },
        { kind: "bold", glyph: "bold", tip: "Bold", keys: "⌘B" },
        { kind: "italic", glyph: "italic", tip: "Italic", keys: "⌘I" },
        { kind: "code", glyph: "code", tip: "Code: over several lines, a code block" },
        { kind: "link", glyph: "link", tip: "Link: to a copied address if there is one", keys: "⌘K" },
        { kind: "" },
        { kind: "bullet", glyph: "list", tip: "List" },
        { kind: "number", glyph: "list-ordered", tip: "Numbered list" },
        { kind: "task", glyph: "list-todo", tip: "Task list" },
        { kind: "quote", glyph: "text-quote", tip: "Quote" }
    ]

    // A shadow keeps it apart from the text under it, as the kit's menus (AppMenu)
    RectangularShadow {
        anchors.fill: bar
        radius: bar.radius
        blur: 24
        offset.y: 6
        color: Qt.rgba(0, 0, 0, 0.6)
    }
    Rectangle {
        id: bar
        width: row.width + 8; height: row.height + 8
        radius: 8
        color: root.c.raised        // a step up from the note's background, as a card
        border.width: 1; border.color: root.c.divider
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
        PressGuard {}

        Row {
            id: row
            anchors.centerIn: parent
            spacing: 2
            Repeater {
                model: root.buttons
                delegate: Item {
                    id: slot
                    required property var modelData
                    width: modelData.kind ? 28 : 9; height: 28
                    Rectangle {
                        visible: !slot.modelData.kind
                        anchors.centerIn: parent
                        width: 1; height: 16
                        color: root.c.line
                    }
                    AppIconButton {
                        visible: slot.modelData.kind !== ""
                        anchors.fill: parent
                        c: root.c
                        glyph: slot.modelData.glyph || ""
                        glyphSize: 15
                        glyphColor: root.c.text
                        tip: slot.modelData.tip || ""
                        keys: slot.modelData.keys || ""
                        tipSide: "above"
                        onClicked: root.act(slot.modelData.kind)
                    }
                }
            }
        }
    }
}
