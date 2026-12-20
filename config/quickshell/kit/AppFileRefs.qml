import QtQuick
import Quickshell
import qs

// The files a text names, under it (#3893): Claude's questions and replies point at screenshots in /tmp ("before and
// after: /tmp/n3890/before-crop.png and after-crop.png") that couldn't be opened from Tasks. Pictures only, as a
// thumbnail with its name; a click shows it big over the screen (AppImagePreview: ← → through them, Esc). A bare name
// right after a path ("…/before.png and after.png") is read in that path's folder. One that doesn't load (gone, or not
// a file) isn't shown, so a path in a command or a code block costs nothing. A task's own files: Attachments (#3894).
// Files given with image false (another file dropped into your message, #4172) show as chips (AppFileChip) instead.
Flow {
    id: refs
    required property var c
    property string text: ""
    property var files: find(text)          // or given: your pasted pictures and files (ClaudeThread, #3937)
    readonly property var pictures: files.filter(f => f.image !== false)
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
        if (!pictures.length) return
        preview.active = true
        preview.item.open(pictures, i, QsWindow.window)
    }

    Repeater {
        model: refs.files
        delegate: Item {
            id: ref
            required property var modelData
            readonly property bool file: modelData.image === false
            visible: file || thumb.status === Image.Ready
            width: file ? chip.width : Math.max(thumb.paintedWidth + 8, label.width)
            height: file ? chip.height : thumb.paintedHeight + 10 + label.height
            AppFileChip {
                id: chip
                visible: ref.file
                c: refs.c
                name: ref.modelData.name
                path: ref.modelData.path
            }
            // A picture: its thumbnail in a frame, the name under it
            Rectangle {
                visible: !ref.file
                width: thumb.paintedWidth + 8; height: thumb.paintedHeight + 8
                radius: 8
                color: hover.hovered ? refs.c.hover : Qt.rgba(refs.c.line.r, refs.c.line.g, refs.c.line.b, 0.35)
                Image {
                    id: thumb
                    autoTransform: true      // a phone's photo stored on its side shows upright (#4259)
                    x: 4; y: 4
                    width: 200; height: 120
                    // each part encoded: a # or ? in a name cut the address, a %41 in it read as A (#4775)
                    source: ref.file ? "" : "file://" + ref.modelData.path.split("/").map(encodeURIComponent).join("/")
                    sourceSize.width: 400
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    horizontalAlignment: Image.AlignLeft; verticalAlignment: Image.AlignTop
                }
            }
            Text {
                id: label
                textFormat: Text.PlainText
                visible: !ref.file
                y: thumb.paintedHeight + 10
                width: Math.max(thumb.paintedWidth, 60)
                text: ref.modelData.name
                elide: Text.ElideMiddle
                font.family: refs.c.font; font.pixelSize: Theme.size.caption
                color: refs.c.faint
            }
            HoverHandler { id: hover; enabled: !ref.file; cursorShape: Qt.PointingHandCursor }
            TapHandler { enabled: !ref.file; onTapped: refs.openAt(refs.pictures.indexOf(ref.modelData)) }
        }
    }
}
