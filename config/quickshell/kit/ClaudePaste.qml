import QtQuick
import qs
import "ClaudePasted.js" as Pasted

// The pictures pasted (⌘V) or dropped into a message field before it is sent (#3937): thumbnails under the field, a ×
// on each to take it back. lib/paste.py keeps each where it stays (a task's attachments, or Tasks' own folder for a
// project manager and New task), never in /tmp, so the thread's thumbnail and Claude's Read still find it later.
// message(text) gives what is sent: the words, then a line per picture (ClaudePasted.js), and empties the row.
// The kit's (ClaudeThread's field, Tasks' New task): `cli` runs Tasks' paste and unpaste (Tasks' Cli: run(args, then));
// without one, nothing is pasted.
Flow {
    id: box
    required property var c
    property var cli: null
    property var toast: null
    property var where: []              // paste.py's --task ID, --list LIST, or nothing: New task's
    property var files: []              // [{name, path}]
    signal pasted()                     // a picture came in: a task's page reads its attachments again
    visible: files.length > 0
    spacing: 8

    function fail(err) { if (toast) toast.show(err, { danger: true }) }

    // ⌘V (or ⇧Insert) in a field: StandardKey.Paste is Ctrl+V; ⌘ comes as Ctrl or Meta
    function isPaste(e) {
        return e.matches(StandardKey.Paste) || (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
               && !(e.modifiers & Qt.AltModifier) && e.key === Qt.Key_V
    }
    // The clipboard's picture; when it has none, its text as the field pastes it itself
    function paste(field) {
        if (!cli) { if (field) field.paste(); return }
        cli.run(["paste", "--json"].concat(where, ["--"]), (d, err) => {
            if (!d) { fail(err); return }
            if (d.pasted.length) take(d.pasted)
            else if (field) field.paste()
        })
    }
    // Files dropped on the field: its pictures; false when none is one, so the drop can go elsewhere
    function drop(paths) {
        const pics = paths.filter(p => /\.(png|jpe?g|gif|webp|svg|bmp)$/i.test(p))
        if (!pics.length || !cli) return false
        cli.run(["paste", "--json"].concat(where, ["--"], pics), (d, err) => { if (d) take(d.pasted); else fail(err) })
        return true
    }
    function take(list) { files = files.concat(list); pasted() }
    function remove(i) {
        const f = files[i]
        files = files.filter((_, j) => j !== i)
        if (cli) cli.run(["unpaste", "--json", "--", f.path], (d, err) => { if (!d) fail(err) })
    }
    // Cancelled (New task's Esc): none stays behind
    function discard() {
        if (files.length && cli) cli.run(["unpaste", "--json", "--"].concat(files.map(f => f.path)), () => {})
        files = []
    }
    function message(text) {
        const out = Pasted.join(text, files)
        files = []
        return out
    }

    Repeater {
        model: box.files
        delegate: Item {
            id: pic
            required property var modelData
            required property int index
            width: thumb.status === Image.Ready ? thumb.paintedWidth + 8 : 72
            height: thumb.status === Image.Ready ? thumb.paintedHeight + 8 : 72
            Rectangle {
                anchors.fill: parent
                radius: 8
                color: Qt.rgba(box.c.line.r, box.c.line.g, box.c.line.b, 0.35)
                Image {
                    id: thumb
                    x: 4; y: 4
                    width: 120; height: 72
                    source: "file://" + pic.modelData.path
                    sourceSize.width: 240
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    horizontalAlignment: Image.AlignLeft; verticalAlignment: Image.AlignTop
                }
            }
            // Always there, not only under the pointer: it is how a picture pasted by mistake goes
            Rectangle {
                anchors.right: parent.right; anchors.top: parent.top
                anchors.margins: 6
                width: 20; height: 20; radius: 10
                color: xHover.hovered ? box.c.danger : Qt.rgba(0, 0, 0, 0.6)
                Text {
                    anchors.centerIn: parent
                    text: Icons.g("x")
                    font.family: Icons.family; font.pixelSize: 11
                    color: "white"
                }
                HoverHandler { id: xHover; cursorShape: Qt.PointingHandCursor }
                MouseArea { anchors.fill: parent; onClicked: box.remove(pic.index) }
            }
        }
    }
}
