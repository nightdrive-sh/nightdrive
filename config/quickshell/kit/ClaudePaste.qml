import QtQuick
import qs
import "ClaudePasted.js" as Pasted
import "FilePath.js" as FilePath

// The pictures pasted (⌘V) and the files dropped into a message field before it is sent (#3937, #4172): thumbnails and
// file chips (AppFileChip) under the field, a × on each to take it back. lib/paste.py keeps each where it stays (a
// task's attachments, or Tasks' own folder for a project manager and New task), never in /tmp, so the thread's
// thumbnail and Claude's Read still find it later. message(text) gives what is sent: the words, then a line per file
// (ClaudePasted.js), and empties the row.
// The kit's (ClaudeThread's field, Tasks' New task): `cli` runs Tasks' paste and unpaste (Tasks' Cli, an AppCli);
// without one, nothing is pasted.
Flow {
    id: box
    required property var c
    property var cli: null
    property var toast: null
    property var where: []              // paste.py's --task ID, --list LIST, or nothing: New task's
    // [{name, path, image, label?, glyph?, menu?}]: label and glyph name a piece by what it is rather than its file (Ask
    // Claude's selected text: the window's title and its length, #4440; a window's picture has its title beside it, #6104);
    // menu gives it a ▾ beside its ×, and a right
    // click on it does the same: menuRequested, the app's menu (Ask Claude's capture: another part instead, #4441)
    property var files: []
    // Small pills (Ask Claude's field, its demo's 26 px chips, #5488): a file's chip, its × and ▾, and a lower thumbnail
    property bool compact: false
    readonly property int buttonSize: compact ? 16 : 20
    readonly property int thumbHeight: compact ? 40 : 72
    readonly property int labelMax: 180     // px of a picture's label
    signal pasted()                     // a file came in: a task's page reads its attachments again
    signal menuRequested(int index, Item anchor)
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
    // Files dropped on the field, any kind (#4172): paste.py leaves folders out and says so when only those came;
    // false without a cli, so the drop can go elsewhere
    function drop(paths) {
        if (!paths.length || !cli) return false
        cli.run(["paste", "--json"].concat(where, ["--"], paths), (d, err) => { if (d) take(d.pasted); else fail(err) })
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
            readonly property bool image: Pasted.isPicture(modelData)
            readonly property bool labelled: image && !!modelData.label
            // The room its × and ▾ take at the right
            readonly property int buttons: (modelData.menu === true ? 2 : 1) * (box.buttonSize + 4) + (labelled ? 6 : 2)
            readonly property real thumbW: thumb.status === Image.Ready ? thumb.paintedWidth + 8 : box.thumbHeight
            width: !image ? chip.width : thumbW + (labelled ? caption.width + 6 + buttons : 0)
            height: !image ? chip.height : thumb.status === Image.Ready ? thumb.paintedHeight + 8 : box.thumbHeight
            // Another file: its name, a click opens it (room at its right for the ×)
            AppFileChip {
                id: chip
                visible: !pic.image
                c: box.c
                name: pic.modelData.label || pic.modelData.name
                glyph: pic.modelData.glyph || "file"
                path: pic.modelData.path
                compact: box.compact
                room: pic.buttons
            }
            Rectangle {
                visible: pic.image
                anchors.fill: parent
                radius: 8
                color: Qt.rgba(box.c.line.r, box.c.line.g, box.c.line.b, 0.35)
                Image {
                    id: thumb
                    autoTransform: true      // a phone's photo stored on its side shows upright (#4259)
                    x: 4; y: 4
                    width: box.thumbHeight * 5 / 3; height: box.thumbHeight
                    // each part encoded: a # or ? in a name cut the address, a %41 in it read as A (#4775)
                    source: pic.image ? FilePath.url(pic.modelData.path) : ""
                    sourceSize.width: 240
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    horizontalAlignment: Image.AlignLeft; verticalAlignment: Image.AlignTop
                }
                Text {
                    id: caption
                    visible: pic.labelled
                    textFormat: Text.PlainText      // a window's title is anyone's text
                    x: pic.thumbW + 2
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(implicitWidth, box.labelMax)
                    text: pic.modelData.label || ""
                    elide: Text.ElideRight
                    font.family: box.c.font; font.pixelSize: box.compact ? 12 : Theme.size.body
                    color: box.c.text
                }
            }
            AppRightTap {
                enabled: pic.modelData.menu === true
                onTapped: box.menuRequested(pic.index, pic)
            }
            // Its menu, left of the ×
            Rectangle {
                visible: pic.modelData.menu === true
                anchors.right: xButton.left; anchors.rightMargin: 4; anchors.verticalCenter: xButton.verticalCenter
                width: box.buttonSize; height: width; radius: width / 2
                color: menuHover.hovered ? box.c.hover : Qt.rgba(0, 0, 0, 0.6)
                Text {
                    textFormat: Text.PlainText
                    anchors.centerIn: parent
                    text: Icons.g("chevron-down")
                    font.family: Icons.family; font.pixelSize: box.compact ? 9 : 11
                    color: "white"
                }
                HoverHandler { id: menuHover; cursorShape: Qt.PointingHandCursor }
                MouseArea { anchors.fill: parent; onClicked: box.menuRequested(pic.index, pic) }
            }
            // Always there, not only under the pointer: it is how a file pasted by mistake goes
            Rectangle {
                id: xButton
                anchors.right: parent.right; anchors.top: parent.top
                anchors.margins: pic.image && !pic.labelled ? 6 : (pic.height - height) / 2
                anchors.rightMargin: pic.image ? 6 : anchors.margins   // a labelled picture is taller: its × keeps to the edge
                width: box.buttonSize; height: width; radius: width / 2
                color: xHover.hovered ? box.c.danger : Qt.rgba(0, 0, 0, 0.6)
                Text {
                    textFormat: Text.PlainText
                    anchors.centerIn: parent
                    text: Icons.g("x")
                    font.family: Icons.family; font.pixelSize: box.compact ? 9 : 11
                    color: "white"
                }
                HoverHandler { id: xHover; cursorShape: Qt.PointingHandCursor }
                MouseArea { anchors.fill: parent; onClicked: box.remove(pic.index) }
            }
        }
    }
}
