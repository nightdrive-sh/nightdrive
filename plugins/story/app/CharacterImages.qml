import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// A character's pictures, in a row under its page's title and over its text (#4142): files beside its file in the
// story's folder, named after it, their order in .story.json (lib/images.py, `story images`); its Markdown never
// changes. ＋ (or a drop from Files on the title or the row: StoryEditor's DropArea) adds pictures, copied in; a click shows one big
// (AppImagePreview, ← → through them); under the pointer ‹ › move it in the row and × moves it to the trash. Without
// pictures the row takes no room: only a quiet ＋ shows, in the title's line (StoryEditor), so the page is as it was. Read again when the open file changes, after each change here, and when the tree is
// read anew (a picture put there with Files).
Item {
    id: box
    required property QtObject c
    required property QtObject store
    property string node: ""            // the tree row whose pictures these are ("" hides the row)
    property real margin: 0             // the text column's left edge
    signal message(string text, bool danger)

    property var images: []             // [{ path, abs, name }]
    readonly property bool shown: node !== ""
    readonly property bool any: shown && images.length > 0
    visible: any
    implicitHeight: any ? 132 : 0

    onNodeChanged: { images = []; read() }
    Connections {
        target: box.store
        function onRowsChanged() { box.read() }
    }

    // One command at a time; the row read again after each. One asked while another runs (a drop or the picker's
    // answer during the read every change and the 5 s refresh start) waits its turn, for the node it was asked for (#4795)
    property var waiting: []
    function cmd(args, done, forNode) {
        const n = forNode || node
        if (!n) return
        if (runner.running) { waiting = waiting.concat([{ args: args, done: done, node: n }]); return }
        runner.done = done || null
        runner.forNode = n
        runner.command = store.inProject.concat(["images", n, "--json"], args)
        runner.running = true
    }
    function read() { if (node) { if (runner.running) runner.again = true; else cmd([]) } }
    function add(paths) {
        if (paths.length) cmd(["--add"].concat(paths), r => {
            const n = (r.added || []).length
            box.message(n ? "Added " + (n === 1 ? r.added[0].split("/").pop() : n + " pictures") : "Already there", false)
        })
    }
    function remove(img) { cmd(["--remove", img.path], () => box.message("Moved " + img.name + " to the trash", false)) }
    function shift(i, d) {
        const j = i + d
        if (j >= 0 && j < images.length) cmd(["--move", images[i].path, "--to", String(j)])
    }
    function pick() { if (!picker.running) picker.running = true }

    Process {
        id: runner
        property var done: null
        property string forNode: ""
        property bool again: false
        stdout: StdioCollector {
            onStreamFinished: {
                let r
                try { r = JSON.parse(text) } catch (e) { return }
                if (runner.forNode !== box.node) return
                box.images = r.images || []
                if (runner.done) runner.done(r)
            }
        }
        stderr: StdioCollector {
            onStreamFinished: if (text.trim()) box.message(text.trim().split("\n").pop(), true)
        }
        onExited: {
            const w = box.waiting
            if (w.length) { box.waiting = w.slice(1); box.cmd(w[0].args, w[0].done, w[0].node) }
            else if (again) { again = false; box.read() }
        }
    }

    // The desktop's file picker (as Contacts' photo): several at once, pictures only
    Process {
        id: picker
        command: ["zenity", "--file-selection", "--multiple", "--separator=\n", "--title=Add pictures",
                  "--file-filter=Pictures | *.jpg *.jpeg *.png *.webp *.gif *.bmp *.tif *.tiff *.avif *.heic *.svg *.JPG *.JPEG *.PNG *.WEBP"]
        stdout: StdioCollector { id: picked }
        onExited: box.add(picked.text.split("\n").filter(p => p.startsWith("/")))
    }

    LazyLoader {
        id: preview
        active: false
        AppImagePreview { c: box.c; onDismissed: preview.active = false }
    }

    ListView {
        id: list
        x: box.margin
        y: 14
        width: parent.width - box.margin
        height: 104
        orientation: ListView.Horizontal
        spacing: 10
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: box.images
        footer: Item {
            width: 10 + 64; height: 104
            Rectangle {
                x: 10; width: 64; height: 104; radius: 10
                color: addHover.hovered ? box.c.hover : "transparent"
                border.color: box.c.divider; border.width: 1
                Text {
                    anchors.centerIn: parent
                    text: Icons.g("plus")
                    font.family: Icons.family; font.pixelSize: 18
                    color: addHover.hovered ? box.c.text : box.c.faint
                }
                HoverHandler { id: addHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: box.pick() }
            }
        }
        delegate: Item {
            id: item
            required property var modelData
            required property int index
            width: Math.max(56, Math.min(180, thumb.status === Image.Ready ? thumb.paintedWidth : 78))
            height: 104
            Rectangle {
                anchors.fill: parent
                radius: 10
                color: Qt.rgba(box.c.line.r, box.c.line.g, box.c.line.b, 0.35)
                visible: thumb.status !== Image.Ready
            }
            Image {
                id: thumb
                autoTransform: true      // a phone's photo stored on its side shows upright (#4259)
                height: parent.height
                width: 180
                source: "file://" + item.modelData.abs
                sourceSize.height: 208
                fillMode: Image.PreserveAspectFit
                horizontalAlignment: Image.AlignLeft
                asynchronous: true
                cache: false            // a picture replaced under the same name shows anew
            }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler {
                onTapped: {
                    preview.active = true
                    preview.item.open(box.images.map(f => ({ path: f.abs, name: f.name })), item.index, QsWindow.window)
                }
            }
            // Under the pointer: ‹ › its place in the row, × to the trash. MouseAreas, which take the click from the tap
            component Knob: Rectangle {
                id: knob
                property string glyph
                property bool danger: false
                signal clicked()
                width: 22; height: 22; radius: 11
                color: knobHover.hovered ? (danger ? box.c.danger : box.c.primary) : Qt.rgba(0, 0, 0, 0.55)
                Text {
                    anchors.centerIn: parent
                    text: Icons.g(knob.glyph)
                    font.family: Icons.family; font.pixelSize: 12
                    color: "white"
                }
                HoverHandler { id: knobHover; cursorShape: Qt.PointingHandCursor }
                MouseArea { anchors.fill: parent; onClicked: knob.clicked() }
            }
            Knob {
                visible: hover.hovered
                anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 5
                glyph: "x"; danger: true
                onClicked: box.remove(item.modelData)
            }
            Row {
                visible: hover.hovered && box.images.length > 1
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom; anchors.bottomMargin: 5
                spacing: 6
                Knob { visible: item.index > 0; glyph: "chevron-left"; onClicked: box.shift(item.index, -1) }
                Knob { visible: item.index < box.images.length - 1; glyph: "chevron-right"; onClicked: box.shift(item.index, 1) }
            }
        }
    }

    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: box.c.divider; }
}
