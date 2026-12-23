import QtQuick
import Quickshell
import qs
import qs.kit
import "Words.js" as Words

// An open photo's info: when it was taken, the camera, its size and the folder it is in, which a click goes to. At the
// window's right, or in a narrow one along its bottom in two columns
Rectangle {
    id: root
    required property QtObject c
    required property var store
    required property var acts
    property var photo: null
    property bool low: false                // along the bottom
    readonly property real needs: content.height + 44       // high, along the bottom
    signal folderAsked(string folder)
    color: c.raised
    radius: low ? 14 : 0
    clip: true
    // A click on it isn't one on the photo under it
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: e => e.accepted = true }

    // `photos info` of this photo; until it comes, what the timeline knew
    readonly property var facts: photo && store.info && store.info.file === photo.file ? store.info : null
    readonly property bool trashed: !!photo && photo.left !== undefined
    readonly property string folder: photo ? Words.folder(trashed ? photo.from : photo.file) : ""
    function tilde(path) { const home = Quickshell.env("HOME"); return home && path.startsWith(home + "/") ? "~" + path.slice(home.length) : path }

    readonly property var rows: !photo ? [] : [
        { name: "Taken", text: Regional.format(photo.taken.slice(0, 10), "long"),
          more: Regional.time(photo.taken.slice(11, 16)) + (facts && facts.dated !== "exif" ? "  ·  the file’s time" : "") },
        { name: "Camera", text: facts && facts.camera || "" },
        { name: "Size", text: photo.width ? Words.number(photo.width) + " × " + Words.number(photo.height) : "",
          more: (photo.width ? (photo.width * photo.height / 1e6).toFixed(1) + " MP" : "") + (facts ? (photo.width ? "  ·  " : "") + Words.size(facts.size) : "") },
        trashed ? { name: "In Trash", text: Words.left(photo.left), more: photo.from ? "From " + (folder || "Pictures") : "" }
                : { name: "Folder", text: folder || "Pictures", more: tilde(store.library + "/" + photo.file), goes: true },
        { name: "Cloud", text: photo.kept ? "Always kept on this computer" : photo.here ? "" : "Only in the cloud" }
    ].filter(r => r.text || r.more)

    Rectangle { width: root.low ? parent.width : 1; height: root.low ? 1 : parent.height; color: root.c.divider; visible: !root.low }
    Flickable {
        anchors.fill: parent
        anchors.margins: 22
        contentHeight: content.height
        interactive: contentHeight > height
        Column {
            id: content
            width: parent.width
            spacing: 16
            Text {
                width: parent.width
                textFormat: Text.PlainText
                text: root.photo ? Words.name(root.photo.file) : ""
                wrapMode: Text.WrapAnywhere
                maximumLineCount: 3
                elide: Text.ElideRight
                font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
                color: root.c.title
            }
            Row {
                spacing: 6
                visible: !root.trashed
                AppButton { c: root.c; glyph: "external-link"; label: "Open in Files"; onClicked: root.acts.openInFiles(root.photo.file) }
                AppButton { c: root.c; glyph: "copy"; label: "Copy"; tip: "Copy"; keys: "⌘C"; onClicked: root.acts.copy() }
            }
            Grid {
                width: parent.width
                columns: root.low ? 2 : 1
                columnSpacing: 20
                rowSpacing: 14
                Repeater {
                    model: root.rows
                    Column {
                        id: row
                        required property var modelData
                        width: root.low ? (content.width - 20) / 2 : content.width
                        spacing: 3
                        Text {
                            textFormat: Text.PlainText
                            text: row.modelData.name
                            font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.demibold
                            font.letterSpacing: 1.1; font.capitalization: Font.AllUppercase
                            color: root.c.faint
                        }
                        Text {
                            width: parent.width
                            textFormat: Text.PlainText
                            text: row.modelData.text
                            wrapMode: Text.Wrap
                            font.family: root.c.font; font.pixelSize: Theme.size.body
                            font.underline: go.hovered
                            color: row.modelData.goes ? root.c.accent : root.c.text
                            HoverHandler { id: go; enabled: row.modelData.goes === true; cursorShape: Qt.PointingHandCursor }
                            TapHandler { enabled: row.modelData.goes === true; onTapped: root.folderAsked(root.folder) }
                        }
                        Text {
                            width: parent.width
                            visible: text !== ""
                            textFormat: Text.PlainText
                            text: row.modelData.more || ""
                            wrapMode: Text.WrapAnywhere
                            font.family: row.modelData.goes ? root.c.mono : root.c.font; font.pixelSize: Theme.size.small
                            color: root.c.dim
                        }
                    }
                }
            }
        }
    }
}
