import QtQuick
import Quickshell
import qs
import qs.kit
import "FileUrl.js" as FileUrl

// A task's attachments on its page (#3894): the files kept beside it (lib/attach.py), which Claude's tasks_attach and a
// drop from Files put there. A picture is a thumbnail, as the kit's AppFileRefs shows a reply's, and a click shows it big
// (AppImagePreview, ← → through the task's pictures); another file is its name, and a click opens it in its own app. The ×
// under the pointer moves one to Tasks' trash. Read with `tasks attachments` when the task's row has another attached_sig
// (list --json's count and the folder's mtime, which watch.py's read of the lists brings when the folder changes, #4769): not on
// every read, whose task is always a new object.
Column {
    id: box
    required property var c
    required property var toast
    property string taskId: ""
    property var task: ({})            // its row: a new object after each read of the lists
    property var files: []              // [{name, path, size, image}]
    readonly property var pictures: files.filter(f => f.image)
    visible: files.length > 0
    spacing: 12

    Cli { id: cli }
    readonly property bool busy: cli.busy       // TaskWindow closes after it
    // Its folder's count and mtime (attach.py's mark): a file added, removed or renamed, here or by a sync
    readonly property string sig: task.attached_sig || ""
    onSigChanged: read()
    onTaskIdChanged: { files = []; read() }
    function read() {
        if (!taskId) return
        const id = taskId
        cli.run(["attachments", "--json", id], d => { if (d && id === box.taskId) box.files = d.attachments || [] })
    }
    // Files dropped on the page (TaskPage's DropArea) or given otherwise: copied in, then read again
    function attach(paths) {
        if (!taskId || !paths.length) return
        cli.run(["attach", "--json", "--", taskId].concat(paths), (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            files = d.attachments || []
            toast.show("Attached " + (d.attached.length === 1 ? d.attached[0] : d.attached.length + " files"))
        })
    }
    function detach(name) {
        cli.run(["detach", "--json", "--", taskId, name], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            files = d.attachments || []
            toast.show(name + " to the trash")
        })
    }
    function size(n) {
        return n < 1024 ? n + " B" : n < 1048576 ? Math.round(n / 1024) + " kB" : (n / 1048576).toFixed(1) + " MB"
    }

    LazyLoader {
        id: preview
        active: false
        AppImagePreview { c: box.c; onDismissed: preview.active = false }
    }

    Text {
        text: "Attachments"
        font.family: box.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        color: box.c.title
    }
    Flow {
        width: parent.width
        spacing: 8
        Repeater {
            model: box.files
            delegate: Item {
                id: item
                required property var modelData
                readonly property bool pic: modelData.image && thumb.status === Image.Ready
                width: pic ? Math.max(thumb.paintedWidth + 8, label.width) : chip.width
                height: pic ? thumb.paintedHeight + 10 + label.height : chip.height
                // A picture: its thumbnail in a frame, the name under it
                Rectangle {
                    visible: item.pic
                    width: thumb.paintedWidth + 8; height: thumb.paintedHeight + 8
                    radius: 8
                    color: hover.hovered ? box.c.hover : Qt.rgba(box.c.line.r, box.c.line.g, box.c.line.b, 0.35)
                    Image {
                        id: thumb
                        autoTransform: true      // a phone's photo stored on its side shows upright (#4259)
                        x: 4; y: 4
                        width: 200; height: 120
                        source: item.modelData.image ? FileUrl.fromPath(item.modelData.path) : ""
                        sourceSize.width: 400
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                        horizontalAlignment: Image.AlignLeft; verticalAlignment: Image.AlignTop
                    }
                }
                Text {
                    id: label
                    visible: item.pic
                    y: thumb.paintedHeight + 10
                    width: Math.max(thumb.paintedWidth, 60)
                    text: item.modelData.name
                    elide: Text.ElideMiddle
                    font.family: box.c.font; font.pixelSize: Theme.size.caption
                    color: box.c.faint
                }
                // Another file (or a picture that doesn't load): its glyph, name and size
                Rectangle {
                    id: chip
                    visible: !item.pic
                    width: chipRow.implicitWidth + 24 + 26; height: 36      // room for the ×
                    radius: 8
                    color: hover.hovered ? box.c.hover : Qt.rgba(box.c.line.r, box.c.line.g, box.c.line.b, 0.35)
                    Row {
                        id: chipRow
                        x: 12; anchors.verticalCenter: parent.verticalCenter
                        spacing: 8
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: Icons.g("file")
                            font.family: Icons.family; font.pixelSize: 14
                            color: box.c.dim
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.min(implicitWidth, 260)
                            text: item.modelData.name
                            elide: Text.ElideMiddle
                            font.family: box.c.font; font.pixelSize: Theme.size.body
                            color: box.c.text
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: box.size(item.modelData.size)
                            font.family: box.c.font; font.pixelSize: Theme.size.caption
                            color: box.c.faint
                        }
                    }
                }
                HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                TapHandler {
                    onTapped: {
                        if (item.pic) {
                            preview.active = true
                            preview.item.open(box.pictures, box.pictures.findIndex(f => f.path === item.modelData.path), QsWindow.window)
                        } else Qt.openUrlExternally(FileUrl.fromPath(item.modelData.path))
                    }
                }
                // Remove: to Tasks' trash, under the pointer only. The kit's AppIconButton with its tip (#4970), on a dark
                // ground of its own so the × reads over a picture, red under the pointer
                AppIconButton {
                    visible: hover.hovered
                    anchors.right: parent.right; anchors.top: parent.top
                    anchors.margins: item.pic ? 8 : 7
                    width: 22; height: 22
                    c: box.c
                    glyph: "x"; glyphSize: 12
                    color: hovered ? box.c.danger : Qt.rgba(0, 0, 0, 0.55)
                    glyphColor: "white"; hoverGlyphColor: "white"
                    tip: "Move to Tasks' trash"; tipAlign: "right"
                    // A MouseArea, which takes the click, so the thumbnail's own tap doesn't open it as well
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: box.detach(item.modelData.name) }
                }
            }
        }
    }
}
