import QtQuick
import QtQuick.Layouts
import Quickshell.Io
import qs
import qs.kit

// The writing area: the file picked in the tree (or a group's own text, its note), its title over its text, written in with Notes' Markdown editing (the
// kit's MarkdownEditor: the help as one types, the format bar over a selection, saving by itself through `story write`,
// a change made elsewhere taken in or held as a conflict to settle here). Always writing, no reading view: a story is
// written, and its Markdown reads as it is. The text keeps to a column in the middle, as a page.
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
    readonly property int margin: Math.max(c.compact ? 24 : 40, (width - ed.maxWidth) / 2)

    function flush(close) { ed.flush(close) }
    // The keyboard in the text: now, or once the file picked has been read
    function focusText() { if (ed.open && ed.fileId === want) ed.focusText(); else focusNext = true }
    // Before a rename or move of the open file: its place is kept when it comes back under its new id
    function keepPlace() { carry = ed.cursor }

    // Another file picked: what was written saved, the field empty until the new one has been read (FileView)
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
            } else ed.outside(t)
        }
        onFileChanged: reload()
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // The file's title and where it is, and how its saving goes; a conflict's two ways out
        Item {
            Layout.fillWidth: true
            implicitHeight: 62
            visible: root.file !== null
            Text {
                id: title
                x: root.margin; anchors.verticalCenter: parent.verticalCenter
                readonly property real room: Math.min(ed.maxWidth, parent.width - 2 * root.margin) - status.width - 16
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
                x: root.margin + Math.min(ed.maxWidth, parent.width - 2 * root.margin) - width     // at the column's right
                spacing: 8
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

        MarkdownEditor {
            id: ed
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: open
            c: root.c
            command: root.store.inProject
            margin: root.margin
            asideTitle: root.file ? root.file.title : fileId
            onDone: root.done()
            onMessage: (text, danger) => root.message(text, danger)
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
