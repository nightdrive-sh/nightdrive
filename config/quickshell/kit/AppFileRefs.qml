import QtQuick
import Quickshell
import qs

// The files a text names, under it (#3893): Claude's questions and replies point at screenshots in /tmp ("before and
// after: /tmp/n3890/before-crop.png and after-crop.png") that couldn't be opened from Tasks. Pictures only, as a
// thumbnail with its name; a click shows it big over the screen (AppImagePreview: ← → through them, Esc). A bare name
// right after a path ("…/before.png and after.png") is read in that path's folder. One that doesn't load (gone, or not
// a file) isn't shown, so a path in a command or a code block costs nothing. A task's own files: Attachments (#3894).
Flow {
    id: refs
    required property var c
    property string text: ""
    property var files: find(text)          // or given: your pasted pictures (ClaudeThread, #3937)
    visible: files.length > 0
    spacing: 8

    function find(t) {
        const out = [], seen = {}
        let dir = ""
        // A full path (/tmp/…, ~/…, /home/…), or a bare file name with an extension after one has been seen
        const re = /(^|[\s(`'"“])((?:~|\/)[^\s`'"”),;]*\/[^\s`'"”),;]+\.(?:png|jpe?g|gif|webp|svg|bmp))|(^|[\s(`'"“])([\w][\w.-]*\.(?:png|jpe?g|gif|webp|svg|bmp))(?=[\s`'"”),.;:]|$)/g
        let m
        while ((m = re.exec(t || "")) !== null) {
            let path = m[2] || ""
            if (path) {
                path = path.replace(/[.:]+$/, "").replace(/^~(?=\/)/, Quickshell.env("HOME"))
                dir = path.slice(0, path.lastIndexOf("/"))
            } else if (dir && m[4]) path = dir + "/" + m[4]
            if (!path || seen[path]) continue
            seen[path] = true
            out.push({ path: path, name: path.slice(path.lastIndexOf("/") + 1) })
        }
        return out
    }
    // The big view over the screen, made only while it shows
    LazyLoader {
        id: preview
        active: false
        AppImagePreview { c: refs.c; onDismissed: preview.active = false }
    }
    function openAt(i) {
        if (!files.length) return
        preview.active = true
        preview.item.open(files, i)
    }

    Repeater {
        model: refs.files
        delegate: Item {
            id: ref
            required property var modelData
            visible: thumb.status === Image.Ready
            width: Math.max(thumb.paintedWidth + 8, label.width)
            height: thumb.paintedHeight + 10 + label.height
            // A picture: its thumbnail in a frame, the name under it
            Rectangle {
                width: thumb.paintedWidth + 8; height: thumb.paintedHeight + 8
                radius: 8
                color: hover.hovered ? refs.c.hover : Qt.rgba(refs.c.line.r, refs.c.line.g, refs.c.line.b, 0.35)
                Image {
                    id: thumb
                    x: 4; y: 4
                    width: 200; height: 120
                    source: "file://" + ref.modelData.path
                    sourceSize.width: 400
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    horizontalAlignment: Image.AlignLeft; verticalAlignment: Image.AlignTop
                }
            }
            Text {
                id: label
                y: thumb.paintedHeight + 10
                width: Math.max(thumb.paintedWidth, 60)
                text: ref.modelData.name
                elide: Text.ElideMiddle
                font.family: refs.c.font; font.pixelSize: Theme.size.caption
                color: refs.c.faint
            }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            required property int index
            TapHandler { onTapped: refs.openAt(ref.index) }
        }
    }
}
