import QtQuick
import qs
import qs.kit

// The open note's header, at the top of its text as Mail's message header is (the buttons are NoteBar's): its title,
// large and whole (wrapped, not cut), then when it was saved and where its file is. Wide, the two share a line, the
// date whole and the path shortened in the middle; narrow, the path gets a line of its own.
// A click on the title (or Rename, F2, r: rename()) writes in it where it is (#4094): Enter or a click elsewhere renames
// the note (renamed(), shell.qml's, as the Rename panel did), Esc puts it back. The title stays one line of text: a
// line break pasted in becomes a space.
Column {
    id: root
    required property QtObject c
    property var note: null              // Store.note
    property string folder: ""           // the notes' folder, for the path (~/Notes)
    readonly property bool wide: width >= 520
    readonly property bool renaming: input.visible
    property string renameId: ""         // the note being renamed: another one shown (picked, refreshed away) ends it
    property string renameWas: ""        // its title then
    signal renamed(string id, string title)
    signal done()                        // Enter or Esc: the keyboard back to the note (NoteView)
    spacing: 6

    // all: the whole title selected (a key); else the cursor where x, y is (a click)
    function rename(all, x, y) {
        if (!note || renaming) return
        renameId = note.id
        renameWas = note.title
        input.text = note.title
        input.visible = true
        input.forceActiveFocus()
        if (all) input.selectAll()
        else input.cursorPosition = input.positionAt(x, y)
    }
    // ok: Enter or a click elsewhere, which renames it when the title changed; else Esc
    function finish(ok) {
        if (!renaming) return
        const id = renameId, was = renameWas
        const t = input.text.replace(/\s*\n\s*/g, " ").trim()
        input.visible = false                // first: losing the keyboard below calls finish again
        if (input.activeFocus) done()
        if (ok && t && t !== was) renamed(id, t)
    }
    onNoteChanged: if (renaming && (!note || note.id !== renameId)) finish(true)

    Item {
        width: parent.width
        height: input.visible ? Math.max(title.implicitHeight, input.implicitHeight) : title.implicitHeight
        // What the title leaves (an arrow at its first or last line, Tab) isn't a reading key while it is written in:
        // the arrows would step to another note
        Keys.onPressed: e => e.accepted = true
        Text {
            id: title
            width: parent.width
            visible: !input.visible
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            text: root.note ? root.note.title : ""
            font.family: root.c.font; font.pixelSize: root.c.titleSize; font.weight: Theme.weight.demibold; font.letterSpacing: -0.4
            lineHeight: 1.1
            color: root.c.title
            // The title's own width, not the line's: a click past its end isn't on it
            MouseArea {
                width: Math.min(parent.width, parent.contentWidth); height: parent.height
                cursorShape: Qt.IBeamCursor
                onClicked: m => root.rename(false, m.x, m.y)
            }
        }
        // A field's frame around the title, a little outside it, so the text doesn't move when it is written in
        Rectangle {
            visible: input.visible
            x: -10; y: -3; width: parent.width + 20; height: parent.height + 6
            radius: 8
            color: root.c.raised
            border.width: 1; border.color: root.c.primary
        }
        TextEdit {
            id: input
            visible: false
            width: parent.width
            textFormat: TextEdit.PlainText
            wrapMode: TextEdit.Wrap
            font: title.font
            color: root.c.title
            selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
            selectByMouse: true
            onActiveFocusChanged: if (!activeFocus) root.finish(true)
            Keys.onPressed: e => {
                if (TextKeys.key(e, input)) return
                if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) root.finish(true)
                else if (e.key === Qt.Key_Escape) root.finish(false)
                else return
                e.accepted = true
            }
        }
    }
    Item {
        width: parent.width
        height: root.wide ? dateText.implicitHeight : dateText.implicitHeight + pathText.implicitHeight + 2
        Text {
            id: dateText
            width: Math.min(implicitWidth, parent.width)
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: !root.note ? "" : Regional.format(new Date(root.note.modified), "medium")
                + "  " + Regional.format(new Date(root.note.modified), "time")
            font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.faint
        }
        Text {
            id: pathText
            x: root.wide ? dateText.width + 16 : 0
            y: root.wide ? 0 : dateText.implicitHeight + 2
            width: root.wide ? Math.max(0, parent.width - x) : parent.width
            visible: width > 40          // a path cut to a few letters says nothing
            elide: Text.ElideMiddle
            textFormat: Text.PlainText
            text: root.note ? root.folder + "/" + root.note.id : ""
            font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.faint
        }
    }
}
