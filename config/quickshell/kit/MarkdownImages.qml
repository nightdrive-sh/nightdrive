import QtQuick
import Quickshell
import Quickshell.Io
import qs
import "MarkdownMarks.js" as Marks

// Pictures in the Markdown editor's text (#4141, MarkdownEditor.qml): ![](path), drawn as the picture (LiveMarkdown.js)
// and put in by a drop from Files or ⌘V of a picture (a screenshot, a browser's "Copy image", files copied in Files).
// Each is copied into dir (markdown_image.py: one already under base stays where it is) and its link written where it
// was dropped or at the cursor. A click on one shows it big (AppImagePreview, ← → through the text's pictures).
//
// The text leaves see-through room for a picture, its size as drawn (its own, or the text's width at most), and the
// picture is an Image over that room: Qt decodes a picture in its rich text again each time it draws the text, which
// for a photo was tens of ms at every key. Its size is learnt once, by loading it (probe), and the text drawn again.
//
// A link is read relative to base, as written here; one starting ./ or ../ relative to the file's own folder, as
// Markdown elsewhere has it. Notes: both the note's folder. Story: base the story's folder, so a text keeps its
// pictures when it moves in the tree. A web address isn't fetched: it stays a link.
Item {
    id: root
    required property QtObject c
    required property QtObject doc              // MarkdownDoc
    property string filePath: ""                // the open file, absolute: "" takes no pictures in
    property string dir: ""                     // where pictures are copied to ("" the file's folder)
    property string base: ""                    // what links are relative to ("" the file's folder)
    signal message(string text, bool danger)

    readonly property string folder: filePath ? filePath.slice(0, filePath.lastIndexOf("/")) : ""
    readonly property string toDir: dir || folder
    readonly property string toBase: base || folder
    readonly property string script: decodeURIComponent(Qt.resolvedUrl("markdown_image.py").toString().replace(/^file:\/\//, ""))
    property var shown: null                    // the big picture, while it is open
    // markdown_image.py's EXTS as a pattern: keep the two alike (markdowndoc_test.py checks)
    readonly property var exts: /\.(jpe?g|png|webp|gif|bmp|tiff?|avif|heic|svg)$/i

    // A link as the file has it to the file's absolute path, or "" for one that isn't a file here (a web address)
    function path(src) {
        if (/^[a-z][a-z0-9+.-]*:/i.test(src) && !/^file:/i.test(src)) return ""
        let p = src.replace(/^file:\/\//i, "")
        try { p = decodeURIComponent(p) } catch (e) {}
        if (p.startsWith("/")) return p
        if (p.startsWith("~/")) return Quickshell.env("HOME") + p.slice(1)
        const from = /^\.\.?\//.test(p) ? folder : toBase
        if (!from) return ""
        const parts = from.split("/")
        for (const s of p.split("/")) {
            if (s === "..") parts.pop()
            else if (s !== "." && s !== "") parts.push(s)
        }
        return parts.join("/")
    }
    // The address the editor reads it from (MarkdownDoc.imageUrl)
    function url(src) {
        const p = path(src)
        return p ? "file://" + p.split("/").map(encodeURIComponent).join("/") : ""
    }

    property var sizes: ({})                    // its own size by address, [w, h], once loaded
    property var probing: []                    // the addresses being loaded for their size
    readonly property real dpr: Screen.devicePixelRatio || 1

    // Its size as drawn, [w, h]: its own, as wide as the text at most; [1, 1] until it is known; null for one that
    // can't be read (not there, not a picture), which the text shows as its link
    function size(url) {
        const n = sizes[url]
        if (n === null) return null
        if (!n) {
            if (probing.indexOf(url) < 0) probing = probing.concat([url])
            return [1, 1]
        }
        const w = Math.min(n[0], Math.max(16, Math.floor(doc.area.width)))
        return [w, Math.max(1, Math.round(w * n[1] / n[0]))]
    }
    function learnt(url, w, h) {
        sizes[url] = w > 0 && h > 0 ? [w, h] : null
        probing = probing.filter(u => u !== url)
        redrawSoon.restart()
    }
    // The pictures that couldn't be read tried again when drawn next (a file opened: one missing may be there now)
    function forget() { for (const u in sizes) if (sizes[u] === null) delete sizes[u] }
    // The text drawn again (another width, another file's folder, a size learnt)
    function redraw() {
        if (doc.images.length || doc.text.indexOf("![") >= 0) doc.render(doc.anchor(), doc.area.cursorPosition)
    }
    Timer { id: redrawSoon; interval: 1; onTriggered: root.redraw() }

    // ⌘V: true when the clipboard is pictures, taken in here. Its text is empty for a picture alone; files copied in
    // Files are their paths, one a line
    function paste(text) {
        if (!filePath) return false
        if (!text) { run(["paste"], doc.area.cursorPosition); return true }
        const lines = text.split("\n").map(l => l.trim()).filter(l => l)
        // a raw % in a file:// line (not an escape) is taken as it is: decodeURIComponent threw and lost the paste
        const files = lines.map(l => l.startsWith("file://") ? decoded(l.slice(7)) : l)
        if (!files.length || !files.every(f => f.startsWith("/") && exts.test(f))) return false
        run(["add"].concat(files), doc.area.cursorPosition)
        return true
    }
    function decoded(s) { try { return decodeURIComponent(s) } catch (e) { return s } }
    // Files dropped at a place in the text
    function add(files, at) { if (filePath && files.length) run(["add"].concat(files), at) }

    // The place in the text for a point in the field: where the cursor could be (never inside a mark or a picture)
    function placeAt(x, y) { return Marks.settle(doc.marks, doc.text, doc.area.positionAt(x, y), null) }

    // A click on a picture: shown big, with the text's others
    function tap(x, y) {
        const im = doc.imageAt(x, y)
        if (!im) return false
        const list = doc.images.map(i => ({ path: path(i.src), name: path(i.src).split("/").pop() }))
        // Made as it opens, from its file: a layer window, which a test's offscreen Quickshell can't load
        if (!shown) {
            const comp = Qt.createComponent("AppImagePreview.qml")
            if (comp.status !== Component.Ready) { message("Can't show the picture: " + comp.errorString(), true); return true }
            shown = comp.createObject(root, { c: root.c })
            shown.dismissed.connect(() => { const s = shown; shown = null; s.destroy() })
        }
        shown.open(list, doc.images.indexOf(im), QsWindow.window)
        return true
    }

    function run(args, at) {
        // The text on each side of the place, to find it again once the script is done: text typed meanwhile moves it
        const p = runner.createObject(root, { at: at, forFile: filePath, before: doc.text.slice(0, at), after: doc.text.slice(at) })
        p.command = ["python3", "-I", script].concat([args[0], "--dir", toDir, "--base", toBase, "--"], args.slice(1))
        p.running = true
    }
    // Its links written in, each a picture of its own line when more than one
    function took(r, at, forFile, before, after) {
        if (forFile !== filePath) return
        if (r.skipped && r.skipped.length) message("Not a picture: " + r.skipped.join(", "), true)
        if (!r.links || !r.links.length) return
        const s = r.links.map(l => "![](" + l + ")").join("\n")
        doc.insert(placeAgain(at, before, after), s)
    }
    // The place taken before the script ran, where it is now (#4775): the same when the text before it is unchanged,
    // as far from the end when only the text before it changed, else the cursor's
    function placeAgain(at, before, after) {
        const t = doc.text
        if (t.startsWith(before)) return at
        if (t.endsWith(after)) return t.length - after.length
        return Math.max(0, Math.min(doc.area.cursorPosition, doc.length))
    }

    // Each picture loaded once at its own size, to learn it
    Repeater {
        model: root.probing
        Item {
            required property string modelData
            Image {
                autoTransform: true      // a phone's photo stored on its side shows upright (#4259)
                source: parent.modelData
                asynchronous: true
                cache: false
                visible: false
                onStatusChanged: {
                    if (status === Image.Ready) root.learnt(parent.modelData, implicitWidth, implicitHeight)
                    else if (status === Image.Error) root.learnt(parent.modelData, 0, 0)
                }
            }
        }
    }

    // The pictures over their room in the text, scrolling with it (children of the field); a picture in a selection
    // tinted as the selection is
    FontMetrics { id: fm; font: root.doc.area.font }
    Item {
        parent: root.doc.area
        anchors.fill: parent
        Repeater {
            model: root.doc.images.length
            Item {
                id: pic
                required property int index
                readonly property var im: root.doc.images[index] || null
                readonly property var sz: (im && root.doc.shown !== undefined ? root.size(im.url) : null) || [1, 1]
                readonly property rect at: im && root.doc.shown !== undefined ? root.doc.area.positionToRectangle(im.from) : Qt.rect(0, 0, 0, 0)
                visible: !!im && !root.doc.raw && sz[0] > 1
                // On the line's baseline, as Qt puts its room: a picture taller than the text is the line's height
                // itself, a small one has the letters' descent below it
                x: at.x; y: at.y + (at.height > sz[1] + 0.5 ? at.height - sz[1] - fm.descent : 0)
                width: sz[0]; height: sz[1]
                Image {
                    autoTransform: true      // a phone's photo stored on its side shows upright (#4259)
                    anchors.fill: parent
                    source: pic.im ? pic.im.url : ""
                    sourceSize: Qt.size(Math.ceil(pic.width * root.dpr), Math.ceil(pic.height * root.dpr))
                    asynchronous: true
                    smooth: true; mipmap: true
                }
                Rectangle {
                    anchors.fill: parent
                    color: root.c.textSel
                    opacity: 0.5
                    visible: pic.im !== null && root.doc.selectionStart <= pic.im.from && pic.im.from < root.doc.selectionEnd
                }
            }
        }
    }

    Component {
        id: runner
        Process {
            id: proc
            property int at: 0
            property string forFile: ""
            property string before: ""
            property string after: ""
            stdout: StdioCollector {
                onStreamFinished: {
                    let r = null
                    try { r = JSON.parse(text) } catch (e) {}
                    if (r) root.took(r, proc.at, proc.forFile, proc.before, proc.after)
                }
            }
            stderr: StdioCollector {
                onStreamFinished: if (text.trim()) root.message(text.trim().split("\n").pop(), true)
            }
            onExited: destroy(3000)     // its output may still be on the way
        }
    }

}
