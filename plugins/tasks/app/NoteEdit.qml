import QtQuick
import qs
import qs.kit

// A task's note being written (#3874), in the place of NoteView: the Markdown as text, in a frame that takes the
// note's room. ⌘S or ⌘⏎ saves. Esc leaves it when nothing was changed; with changes, the first Esc says what a second
// one does (throws them away), so a long note isn't lost to one key. ⏎ is a new line, Tab a tab's worth of spaces.
Item {
    id: ed
    required property var c
    property string original: ""
    property bool busy: false
    property bool warned: false
    readonly property bool dirty: edit.text !== original
    signal save(string text)
    signal cancel()

    function start(text) {
        original = text || ""
        edit.text = original
        warned = false
        busy = false
        edit.cursorPosition = edit.length
        edit.forceActiveFocus()
    }
    // What is written and where, kept over a reload (ViewKeep, #4176); resume() puts it back after start()
    readonly property string text: edit.text
    readonly property bool typing: edit.focus
    readonly property int cursor: edit.cursorPosition
    function resume(text, cursor, typing) {
        edit.text = text
        edit.cursorPosition = Math.max(0, Math.min(cursor, edit.length))
        if (!typing) edit.focus = false
    }
    function leave() {
        if (dirty && !warned) { warned = true; warnTimer.restart(); return }
        cancel()
    }
    Timer { id: warnTimer; interval: 4000; onTriggered: ed.warned = false }

    Rectangle {
        id: frame
        anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right
        anchors.bottom: foot.top; anchors.bottomMargin: 12
        radius: ed.c.radius
        color: ed.c.raised
        border.width: 1
        border.color: edit.activeFocus ? Qt.rgba(ed.c.primary.r, ed.c.primary.g, ed.c.primary.b, 0.6) : ed.c.divider
        clip: true
        Flickable {
            id: flick
            anchors.fill: parent; anchors.margins: 16
            contentWidth: width; contentHeight: edit.implicitHeight
            boundsBehavior: Flickable.StopAtBounds
            TouchScroll { view: flick }
            // The caret stays in sight as the text grows past the frame
            function follow(r) {
                if (r.y < contentY) contentY = r.y
                else if (r.y + r.height > contentY + height) contentY = r.y + r.height - height
            }
            TextEdit {
                id: edit
                width: flick.width
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.Wrap
                font.family: ed.c.font; font.pixelSize: ed.c.textSize
                color: ed.c.text
                selectionColor: ed.c.textSel; selectedTextColor: ed.c.textSelText; selectByMouse: true
                onCursorRectangleChanged: flick.follow(cursorRectangle)
                onTextChanged: ed.warned = false
                Keys.onPressed: e => {
                    if (TextKeys.key(e, edit)) return
                    const ctrl = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
                    if (ctrl && (e.key === Qt.Key_S || e.key === Qt.Key_Return || e.key === Qt.Key_Enter)) {
                        if (!ed.busy) { ed.busy = true; ed.save(edit.text) }
                    } else if (e.key === Qt.Key_Escape) ed.leave()
                    else if (e.key === Qt.Key_Tab) edit.insert(edit.cursorPosition, "    ")
                    else if (e.key === Qt.Key_Backtab) {}
                    else return
                    e.accepted = true
                }
            }
        }
    }

    // What the keys do here, and the warning before changes are thrown away
    Item {
        id: foot
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        height: 36
        Text {
            anchors.left: parent.left; anchors.right: buttons.left; anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            elide: Text.ElideRight
            text: ed.warned ? "Esc again throws the changes away." : "Markdown: # heading, - list, - [ ] checkbox, **bold**, `code`"
            font.family: ed.c.font; font.pixelSize: Theme.size.small
            color: ed.warned ? ed.c.danger : ed.c.faint
        }
        Row {
            id: buttons
            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            spacing: 8
            AppButton { large: true; c: ed.c; quiet: true; label: "Cancel"; onClicked: ed.leave() }
            AppButton {
                large: true
                c: ed.c; strong: true; glyph: "check"; label: "Save"
                busy: ed.busy
                onClicked: if (!ed.busy) { ed.busy = true; ed.save(edit.text) }
            }
        }
    }
}
