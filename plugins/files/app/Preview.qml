import QtQuick
import QtQuick.Layouts
import Quickshell.Io
import qs
import qs.kit
import "Format.js" as Format
import "kit/Printable.js" as Printable
import "Video.js" as Video

// The pane at the right: the picked file's picture, or the start of its text, then what it is (type, size, when it
// changed, a picture's size, a folder's count, a link's target, a G-code's print time and filament) and where it is.
// lib/peek.py reads it, a moment after the pick stops moving, so j held down a long list doesn't start a read for
// every row. Several marked: their count and size. A sound gets a player under its facts (AudioPlayer: a click plays
// it), a video one in its picture's place where Qt Multimedia is (VideoPlayer, #3430); either stops when another file
// is picked, the pane hides or the big preview opens. i hides it, and a narrow window leaves it out. In the columns
// (ColumnView) it is the last one, and the pane stays hidden.
Rectangle {
    id: root
    required property QtObject c
    required property var app
    property var file: app.picked        // the columns' last slot holds it between folders (ColumnView)
    color: "transparent"

    property var info: null
    property string asked: ""
    property string askedAs: ""          // that file as it was then
    Timer { id: settle; interval: 120; onTriggered: root.read() }
    // Only while it shows: the window has two (the pane, and the columns' last one), and one hidden reads nothing
    onFileChanged: if (visible) settle.restart()
    onVisibleChanged: if (visible) settle.restart()
    function read() {
        const p = file ? file.path : ""
        if (!p) { info = null; asked = askedAs = ""; return }
        // The rows come anew in a search too, and in the trash: read again only when this one's size or time changed
        const as = file.size + " " + (file.modified ? file.modified.valueOf() : "")
        if (p === asked && as === askedAs && info) return
        asked = p
        askedAs = as
        if (peeker.running) peeker.running = false
        // A file in an archive is taken out first, into the window's slot (Archive, lib/members.py)
        peeker.command = file.member !== undefined ? app.archive.peek(file, false) : ["python3", app.helper, "--wire", "peek", Format.wire(p)]
        peeker.running = true
    }
    // Read again whatever its size and time say (the window's previewAgain)
    function again() { asked = ""; if (visible) settle.restart() }
    Process {
        id: peeker
        stdout: StdioCollector {
            onStreamFinished: {
                try { const d = JSON.parse(text); if (d.path === root.asked) root.info = d } catch (e) { root.info = null }
            }
        }
    }
    readonly property bool fresh: info && file && info.path === file.path
    readonly property bool isVideo: fresh && info.video === true && Video.supported(root)
    // Not while the big preview is open, which plays it itself
    readonly property string playPath: fresh && visible && !app.quick.open ? info.file || info.path : ""

    Rectangle { anchors.left: parent.left; width: 1; height: parent.height; color: root.c.divider }

    Flickable {
        id: previewFlick
        TouchScroll { view: previewFlick }
        anchors.fill: parent
        anchors.leftMargin: 20; anchors.rightMargin: 18; anchors.topMargin: 18
        contentHeight: col.implicitHeight + 24
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ColumnLayout {
            id: col
            width: parent.width
            spacing: 10

            // Several marked: what they come to
            Text {
                visible: root.app.marked.length > 1
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: root.app.marked.length + " marked" + (root.app.markedSize ? ", " + Format.size(root.app.markedSize) : "")
                color: root.c.accent; font.family: root.c.font; font.pixelSize: Theme.size.small
            }

            Image {
                id: pic
                autoTransform: true      // a phone's photo stored on its side shows upright (#4259)
                visible: source != "" && status !== Image.Error && !root.isVideo
                Layout.fillWidth: true
                Layout.preferredHeight: visible ? Math.min(root.height * 0.5, paintedHeight || 200) : 0
                fillMode: Image.PreserveAspectFit
                horizontalAlignment: Image.AlignLeft
                asynchronous: true
                cache: false
                source: !root.fresh ? "" : root.info.image === true ? Format.imageUrl(root.info) : root.info.picture ? Format.url(root.info.picture) : ""
                sourceSize.width: 640
            }
            VideoPlayer {
                visible: root.isVideo
                Layout.fillWidth: true
                Layout.preferredHeight: visible ? implicitHeight : 0
                maxHeight: root.height * 0.5
                c: root.c
                path: visible ? root.playPath : ""
                poster: visible && root.info.picture ? Format.url(root.info.picture) : ""
                duration: visible && root.info.duration ? root.info.duration : 0
            }
            Text {
                visible: !pic.visible && !root.isVideo && root.file !== null
                text: Icons.g(root.file ? (root.file.dir ? "folder" : Format.glyph(root.file)) : "file")
                font.family: Icons.family; font.pixelSize: 44
                color: root.file && root.file.dir ? root.c.primary : root.c.faint
                Layout.topMargin: 6; Layout.bottomMargin: 4
            }
            Text {
                visible: root.file !== null
                Layout.fillWidth: true
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                text: root.file ? root.file.name : ""
                color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
            }
            // Its facts, a line each
            Repeater {
                model: {
                    const i = root.fresh ? root.info : null, f = root.file
                    if (!f) return []
                    const out = []
                    if (i) out.push(i.kind + (i.executable ? ", runs as a program" : ""))
                    if (i && i.dir && i.items !== null && i.items !== undefined)
                        out.push(i.items === 0 ? "Empty" : i.items + (i.items === 1 ? " item" : " items") + (i.hidden ? " and " + i.hidden + " hidden" : ""))
                    if (!f.dir) out.push(Format.size(f.size))
                    if (i && i.pixels) out.push(i.pixels[0] + " × " + i.pixels[1])
                    if (i && i.image === true && (pic.source == "" || pic.status === Image.Error)) out.push("Can't show this picture")
                    if (i && i.duration && !i.audio && !root.isVideo) out.push(Format.length(i.duration))   // the players show it
                    if (i && i.print) {             // a G-code's, as its slicer wrote them (peek.py, gcode.py)
                        if (i.print.time) out.push("Prints in " + i.print.time)
                        if (i.print.filament) out.push("Filament " + i.print.filament)
                        if (i.print.layer) out.push("Layer height " + i.print.layer)
                    }
                    if (root.app.trashShown) {
                        out.push("From " + root.app.tilde(Format.parent(f.origin)))
                        out.push("Deleted " + Regional.format(f.modified, "medium") + " " + Regional.time(String(f.modified).slice(11, 16)))
                    } else if (i) out.push("Modified " + Regional.format(i.modified, "medium") + " " + Regional.time(i.modified.slice(11, 16)))
                    if (i && i.link) out.push("Link to " + i.link)
                    return out
                }
                delegate: Text {
                    required property string modelData
                    Layout.fillWidth: true
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    text: modelData
                    color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
                }
            }
            // Print, for what can be (PrintPanel, ⌘P): Files has no menu of a file's own, so the pane is its place
            AppButton {
                visible: root.file !== null && !root.file.dir && !root.app.trashShown && !root.app.inArchive
                         && root.app.marked.length <= 1 && Printable.kind(root.file.name) !== ""
                Layout.topMargin: 4
                c: root.c; glyph: "printer"; label: "Print"; tip: "Print it"; keys: "⌘P"; tipAlign: "left"
                onClicked: root.app.printing.ask()
            }
            // A sound: play it here
            AudioPlayer {
                visible: root.fresh && root.info.audio === true
                Layout.fillWidth: true
                Layout.topMargin: 4
                c: root.c
                path: visible ? root.playPath : ""
                duration: visible && root.info.duration ? root.info.duration : 0
                title: root.file ? root.file.name : ""
            }
            // The start of a text, as it is
            Rectangle {
                visible: root.fresh && root.info.text !== undefined && root.info.text !== ""
                Layout.fillWidth: true
                Layout.topMargin: 6
                Layout.preferredHeight: textView.implicitHeight + 20
                radius: 8
                color: root.c.hover
                clip: true
                Text {
                    id: textView
                    x: 10; y: 10
                    width: parent.width - 20
                    textFormat: Text.PlainText
                    wrapMode: Text.WrapAnywhere
                    maximumLineCount: 40
                    elide: Text.ElideRight
                    text: root.fresh && root.info.text ? root.info.text : ""
                    color: root.c.text; font.family: root.c.mono; font.pixelSize: Theme.size.caption
                }
            }
            // Nothing picked: the pane stays empty, keeping its width and background (#5212)
        }
    }
}
