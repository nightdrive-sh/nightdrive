import QtQuick
import qs
import qs.kit

// A line of text written with a controller (#6044: a game's launch options): the line, and in the controller's mode a keyboard
// under it. The d-pad picks a key and A types it, X erases, Y is a space, LB and RB move the cursor, B leaves. A real
// keyboard writes in the line at any time, and without a controller only the line shows. The arrows and Enter are the drawn
// keyboard's while it shows, as Controllers sends the stick and A as those root.
Item {
    id: root
    required property QtObject c
    property real k: 1
    property bool tv: false
    property string title: ""
    property string was: ""
    readonly property alias text: field.text
    readonly property bool changed: text !== was
    signal saved(string text)
    signal closed()

    // Twelve columns; the last row's keys are wider
    readonly property var letters: shift ? ["!@#$^&*()[]~", "QWERTYUIOP\\|", "ASDFGHJKL<>?", "ZXCVBNM{}`-_"]
                                         : ["1234567890-=", "qwertyuiop%_", "asdfghjkl.,:", "zxcvbnm/\"';+"]
    readonly property var rows: letters.map(r => r.split("").map(t => ({ id: "", text: t, w: 1 }))).concat([[
        { id: "shift", glyph: "arrow-big-up", w: 1 }, { id: "left", glyph: "chevron-left", w: 1 }, { id: "right", glyph: "chevron-right", w: 1 },
        { id: "", label: "Space", text: " ", w: 3 }, { id: "", label: "%command%", text: "%command%", w: 2 },
        { id: "erase", glyph: "delete", w: 1 }, { id: "save", label: "Save", w: 3 }]])
    property bool shift: false
    property int line: 1
    property int col: 0                 // of the twelve: the key over it is the picked one
    function keyAt(r, column) {
        for (let i = 0, at = 0; i < rows[r].length; i++) {
            if (column < at + rows[r][i].w) return { i: i, from: at }
            at += rows[r][i].w
        }
        return { i: 0, from: 0 }
    }
    readonly property int picked: keyAt(line, col).i

    function open(text) {
        was = text
        field.text = text
        field.cursorPosition = text.length
        shift = false; line = 1; col = 0
        field.forceActiveFocus()
    }
    function move(dir) {
        if (dir === "up") line = Math.max(0, line - 1)
        else if (dir === "down") line = Math.min(rows.length - 1, line + 1)
        else {
            const now = keyAt(line, col)
            const to = dir === "left" ? now.from - 1 : now.from + rows[line][now.i].w
            col = (to + 12) % 12        // round the edge: Save is far from the letters
        }
    }
    function type(text) { field.remove(field.selectionStart, field.selectionEnd); field.insert(field.cursorPosition, text) }
    function erase() {
        if (field.selectedText) field.remove(field.selectionStart, field.selectionEnd)
        else if (field.cursorPosition > 0) field.remove(field.cursorPosition - 1, field.cursorPosition)
    }
    function step(by) { field.cursorPosition = Math.max(0, Math.min(field.length, field.cursorPosition + by)) }
    function act(key) {
        const now = key || rows[line][picked]
        if (now.id === "shift") shift = !shift
        else if (now.id === "left") step(-1)
        else if (now.id === "right") step(1)
        else if (now.id === "erase") erase()
        else if (now.id === "save") saved(text)
        else type(now.text)
    }
    // The controller's buttons (the window's pad)
    function pad(button) {
        if (button === "a") act()
        else if (button === "b") closed()
        else if (button === "x") erase()
        else if (button === "y") type(" ")
        else if (button === "lb") step(-1)
        else if (button === "rb") step(1)
        else move(button)
    }

    Column {
        anchors.centerIn: parent
        width: Math.min(Math.round(780 * root.k), root.width - 2 * Math.round(36 * root.k))
        spacing: Math.round(16 * root.k)
        Text {
            width: parent.width
            text: root.title
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: root.c.title
            font { family: root.c.font; pixelSize: Theme.px(22 * root.k); weight: Theme.weight.demibold }
        }
        Rectangle {
            width: parent.width
            height: Math.round(52 * root.k)
            radius: Math.round(10 * root.k)
            color: Qt.lighter(root.c.solid, 1.25)
            border { width: 2; color: root.c.primary }
            TextInput {
                id: field
                anchors { fill: parent; leftMargin: Math.round(16 * root.k); rightMargin: Math.round(16 * root.k) }
                verticalAlignment: TextInput.AlignVCenter
                clip: true
                maximumLength: 2000
                color: root.c.text
                selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
                selectByMouse: true
                font { family: Theme.mono; pixelSize: Theme.px(15 * root.k) }
                cursorDelegate: Rectangle { width: Math.max(2, Math.round(2 * root.k)); color: root.c.primary; visible: field.activeFocus }
                Keys.onPressed: e => {
                    const enter = e.key === Qt.Key_Return || e.key === Qt.Key_Enter
                    const way = { [Qt.Key_Left]: "left", [Qt.Key_Right]: "right", [Qt.Key_Up]: "up", [Qt.Key_Down]: "down" }[e.key]
                    if (e.key === Qt.Key_Escape) { if (!e.isAutoRepeat) root.closed() }
                    else if (enter) { if (e.isAutoRepeat) {} else if (root.tv) root.act(); else root.saved(root.text) }
                    else if (root.tv && way && !e.modifiers) root.move(way)
                    else if (e.key !== Qt.Key_Tab && e.key !== Qt.Key_Backtab) return
                    e.accepted = true
                }
            }
        }
        Column {
            id: board
            visible: root.tv
            spacing: Math.round(6 * root.k)
            readonly property real unit: (parent.width - 11 * spacing) / 12
            Repeater {
                model: root.rows
                Row {
                    id: row
                    required property var modelData
                    required property int index
                    spacing: board.spacing
                    Repeater {
                        model: row.modelData
                        Rectangle {
                            id: cap
                            required property var modelData
                            required property int index
                            readonly property bool on: row.index === root.line && index === root.picked
                            readonly property bool lit: modelData.id === "shift" && root.shift
                            width: modelData.w * board.unit + (modelData.w - 1) * board.spacing
                            height: Math.round(46 * root.k)
                            radius: Math.round(8 * root.k)
                            color: on ? root.c.primary : Qt.lighter(root.c.solid, lit ? 1.9 : 1.25)
                            Text {
                                anchors { fill: parent; margins: 3 }
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                fontSizeMode: Text.HorizontalFit
                                minimumPixelSize: 7
                                text: cap.modelData.glyph ? Icons.g(cap.modelData.glyph) : cap.modelData.label || cap.modelData.text
                                textFormat: Text.PlainText
                                color: cap.on ? root.c.bg : root.c.text
                                font { family: cap.modelData.glyph ? Icons.familyLight : root.c.font; pixelSize: Theme.px(16 * root.k) }
                            }
                            TapHandler { onTapped: { root.line = row.index; root.act(cap.modelData) } }
                        }
                    }
                }
            }
        }
        Flow {
            width: parent.width
            spacing: Math.round(8 * root.k)
            Repeater {
                model: root.tv ? [["A", "Type"], ["X", "Erase"], ["Y", "Space"], ["LB", ""], ["RB", "Cursor"], ["B", "Back"]]
                               : [["Enter", "Save"], ["Esc", "Back"]]
                Row {
                    required property var modelData
                    spacing: Math.round(6 * root.k)
                    KeyCap { id: hint; c: root.c; keys: modelData[0]; capSize: Math.round(22 * root.k) }
                    Text {
                        visible: text !== ""
                        anchors.verticalCenter: hint.verticalCenter
                        rightPadding: Math.round(10 * root.k)
                        text: modelData[1]
                        color: root.c.dim
                        font { family: root.c.font; pixelSize: Theme.px(13 * root.k) }
                    }
                }
            }
        }
    }
}
