import QtQuick
import QtQuick.Layouts
import Quickshell.Io
import qs
import qs.kit
import "Drafts.js" as Drafts

// The writing area: the file picked in the tree (or a group's own text, its note), its title over its text, written in with Notes' Markdown editing (the
// kit's MarkdownEditor: the help as one types, the format bar over a selection, saving by itself through `story write`,
// a change made elsewhere taken in or held as a conflict to settle here). Always writing, no reading view: a story is
// written, and its Markdown reads as it is. The text keeps to a column in the middle, as a page. Claude's drafts in it
// are marked over the text by DraftLayer, with their keys here (draftKey), #4118.
Item {
    id: root
    required property QtObject c
    required property QtObject store
    signal message(string text, bool danger)   // for the window's toast
    signal done()                              // Esc: the keyboard to the tree

    readonly property var file: store.file
    readonly property string want: file ? file.doc : ""     // the file its text is in (a group's note)
    readonly property bool busy: ed.busy
    readonly property bool writing: ed.focused
    property int carry: -1                     // the cursor to keep when the open file comes back under a new id
    property bool focusNext: false             // the keyboard into the next file once it has been read
    // Room on the left for a draft line's ✓ and ✕ (DraftLayer)
    property real corner: 0       // what the window's Claude button takes of the top right corner (#5131)
    readonly property int margin: Math.max(c.compact ? 24 : 64, (width - ed.maxWidth) / 2)
    property bool onePane: false  // a narrow window shows the text alone: ← before its title goes to the tree (#5135)
    readonly property real start: onePane ? Math.max(margin, backButton.x + backButton.width + 8) : margin   // the title's left
    readonly property string text: ed.text
    readonly property var editor: ed           // for its overlay, whose own ed would hide the id
    property string seek: ""                   // a draft to show once the file it is in has been read (openDraft)
    readonly property string characters: "Characters"     // lib/projects.py CHARACTERS: whose files get a row of pictures

    function flush(close) { ed.flush(close) }
    readonly property var unsaved: ed.unsaved  // over a reload (shell.qml's AppKeep)
    function putBack(unsaved) { ed.putBack(unsaved) }
    // The keyboard in the text: now, or once the file picked has been read
    function focusText() { if (ed.open && ed.fileId === want) ed.focusText(); else focusNext = true }
    // Before a rename or move of the open file: its place is kept when it comes back under its new id
    function keepPlace() { carry = ed.cursor }

    // A draft shown: the cursor on its first line, the keyboard in the text. In the open file now, else once the file
    // the app picks for it has been read. False when it isn't in the open text.
    function showDraft(id) {
        const p = Drafts.parts(ed.text).find(x => x.id === id)
        if (!p || ed.fileId !== want) return false
        ed.moveTo(p.lines.length ? Drafts.lines(ed.text)[p.lines[0]].start : p.from)
        ed.focusText()
        return true
    }
    function seekDraft(id) { seek = id; focusNext = true }

    // In a draft's line: ⌥⏎ accepts it, ⌥⌫ rejects it (⌘⌫ too: the Mac keys' ⌥⌫ comes so); with ⇧, the whole draft.
    // Elsewhere these keys are the editor's own.
    function draftKey(e) {
        const alt = e.modifiers & Qt.AltModifier, ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        const whole = (e.modifiers & Qt.ShiftModifier) !== 0
        const enter = (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && alt && !ctrl
        const back = e.key === Qt.Key_Backspace && (alt || ctrl)
        if (!enter && !back) return false
        const at = Drafts.at(ed.text, ed.cursor)
        if (!at || (!whole && at.line < 0)) return false
        const r = whole ? Drafts.draft(ed.text, at.part.id, enter) : Drafts.line(ed.text, at.part, at.line, enter)
        if (r) ed.edit(r.changes, r.cursor)
        return true
    }

    // Another file picked: what was written saved (a conflict's kept aside, by clear), the field empty until the new one has been read (FileView)
    onWantChanged: {
        if (ed.fileId === want) return
        focusNext = focusNext || ed.focused      // writing on in the next one: a rename or move of this one
        ed.flush()
        ed.clear()
    }

    FileView {
        id: watch
        path: root.want && root.store.path ? root.store.path + "/" + root.want : ""
        watchChanges: true
        printErrors: false
        onLoaded: {
            const t = text()
            if (ed.fileId !== root.want) {
                ed.load(root.want, t, root.carry, root.focusNext)
                root.carry = -1
                root.focusNext = false
                if (root.seek) { root.showDraft(root.seek); root.seek = "" }
            } else ed.outside(t)
        }
        onFileChanged: reload()
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // The file's title and where it is, and how its saving goes; a conflict's two ways out
        Item {
            id: head
            Layout.fillWidth: true
            implicitHeight: 62
            visible: root.file !== null
            Text {
                id: title
                x: root.start; anchors.verticalCenter: parent.verticalCenter
                readonly property real room: Math.min(ed.maxWidth, parent.width - 2 * root.margin) - (root.start - root.margin) - status.pushed - status.width - 16
                width: Math.min(implicitWidth, room * 0.7)
                textFormat: Text.PlainText
                elide: Text.ElideRight
                text: root.file ? root.file.title : ""
                color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead
                font.weight: Theme.weight.demibold
            }
            // The groups it is in, as two days can each have their Dialogue: "Chapter 1 › Day 2"
            Text {
                anchors.left: title.right; anchors.leftMargin: 12; anchors.baseline: title.baseline
                width: Math.max(0, title.room - title.width - 12)
                textFormat: Text.PlainText
                elide: Text.ElideLeft
                text: {
                    const names = []
                    for (let p = root.file ? root.file.parent : ""; p; ) {
                        const r = root.store.rows.find(x => x.id === p)
                        if (!r) break
                        names.unshift(r.title)
                        p = r.parent
                    }
                    return names.join("  ›  ")
                }
                color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.small
            }
            Row {
                id: status
                anchors.verticalCenter: parent.verticalCenter
                x: root.margin + Math.min(ed.maxWidth, parent.width - 2 * root.margin) - pushed - width     // at the column's right
                readonly property real pushed: Math.max(0, root.corner - Math.max(root.margin, parent.width - root.margin - ed.maxWidth))
                spacing: 8
                // A character without pictures: its first one added here (with pictures, ＋ ends their row)
                AppHeaderButton {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: pictures.shown && !pictures.any
                    c: root.c
                    glyph: "image-plus"
                    tip: "Add a picture"
                    tipAlign: "right"
                    onClicked: pictures.pick()
                }
                AppButton { c: root.c; visible: ed.conflicted; label: "Keep mine"; keys: "⌘S"; onClicked: ed.keepMine() }
                AppButton { c: root.c; visible: ed.conflicted; quiet: true; label: "Keep theirs"; onClicked: ed.keepTheirs(watch.text()) }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: ed.open ? ed.status : ""
                    color: ed.conflicted ? root.c.danger : root.c.faint
                    font.family: root.c.font; font.pixelSize: Theme.size.small
                }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: root.c.divider }
        }

        // A character's pictures, between its title and its text (#4142)
        CharacterImages {
            id: pictures
            Layout.fillWidth: true
            Layout.preferredHeight: implicitHeight
            c: root.c
            store: root.store
            margin: root.margin
            node: root.file && root.file.id.startsWith(root.characters + "/") ? root.file.id : ""
            onMessage: (text, danger) => root.message(text, danger)
        }

        MarkdownEditor {
            id: ed
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: open
            c: root.c
            command: root.store.inProject
            margin: root.margin
            // Pictures put in the text go in the story's Images folder, linked from the story's folder, so a text
            // keeps them as it moves in the tree (#4141)
            filePath: fileId && root.store.path ? root.store.path + "/" + fileId : ""
            imageDir: root.store.path ? root.store.path + "/Images" : ""
            imageBase: root.store.path
            onDone: root.done()
            onMessage: (text, danger) => root.message(text, danger)
            keyFilter: e => root.draftKey(e)
            hideComments: true                 // the draft markers: DraftLayer's card shows them (#4208)
            overlay: Component { DraftLayer { ed: root.editor; c: root.c } }
        }
    }

    // Outside the header, which a group without a text has none of
    AppHeaderButton {
        id: backButton
        visible: root.onePane
        x: 11; y: (head.implicitHeight - height) / 2
        c: root.c; glyph: "arrow-left"; tip: "The tree"; keys: "Esc"; tipAlign: "left"
        onClicked: root.done()
    }

    // Pictures dropped from Files on a character's title or its row of pictures are its own; the text below is left
    // to the editor's own drop
    DropArea {
        id: drop
        width: parent.width
        height: head.height + pictures.height
        enabled: pictures.shown
        keys: ["text/uri-list"]
        onDropped: e => {
            const paths = e.urls.map(u => decodeURIComponent(u.toString().replace(/^file:\/\//, "")))
                                .filter(p => p.startsWith("/"))
            if (!paths.length) return
            e.acceptProposedAction()
            pictures.add(paths)
        }
    }
    Rectangle {
        visible: drop.containsDrag
        width: drop.width; height: drop.height
        radius: 10
        color: Qt.rgba(root.c.primary.r, root.c.primary.g, root.c.primary.b, 0.12)
        border.color: root.c.primary; border.width: 2
        Text {
            anchors.centerIn: parent
            text: "Drop to add to " + (root.file ? root.file.title : "") + "'s pictures"
            font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
            color: root.c.primary
        }
    }

    AppEmpty {
        visible: root.store.loaded && !root.file
        anchors.centerIn: parent
        room: parent.width - 48
        c: root.c
        size: 13
        readonly property var row: root.store.row
        title: !root.store.project ? "Every story has its own folder" : row ? row.title : "Nothing to write in yet"
        text: root.store.error || (!root.store.project ? "with an overview of what it is, and a file for each character."
            : row ? "A group of " + row.children + (row.children === 1 ? " item" : " items")
                    + ". ⏎ writes a text of its own for it, ⇧N adds an item in it."
            : "n makes a file.")
        danger: root.store.error !== ""
    }
}
