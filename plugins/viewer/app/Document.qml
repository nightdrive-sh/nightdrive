import QtQuick
import QtQuick.Pdf
import "kit/FilePath.js" as FilePath

// The open PDF (Qt's PDFium, QtQuick.Pdf: #5445 says why not poppler). Opening reads only the document's table, not its
// pages: each page's size comes at once (pagePointSize, ~11 ms for 400 pages), and its picture only when it comes into
// sight (Pages.qml). What went wrong is `problem`, in words for the window: a missing file, one that isn't a PDF, one
// locked with a password (`locked` while the password is asked: the window's prompt sets `password`, which opens it
// again).
PdfDocument {
    id: doc
    property string path: ""
    readonly property string name: path.slice(path.lastIndexOf("/") + 1)
    readonly property string folder: path.slice(0, Math.max(1, path.lastIndexOf("/")))
    readonly property bool ready: status === PdfDocument.Ready && pageCount > 0
    // [{ w, h }] in points, each page's own: a document may mix sizes (a landscape page, an A3 fold-out)
    property var sizes: []
    property real maxW: 0
    property real maxH: 0
    // Locked with a password: the window asks for it, again while the one given is wrong
    readonly property bool locked: status === PdfDocument.Error && error === "incorrect password"
    readonly property bool missing: status === PdfDocument.Error && error === "file not found"
    readonly property bool wrong: locked && password !== ""    // the password given didn't open it
    property bool refused: false               // the user didn't give one: what stays is the message
    // The document's contents (its outline, if it has one), flattened in order: [{ title, level, page, y }], y in points
    // down the page (0: its top). The sidebar's Contents.
    property var outline: []
    readonly property PdfBookmarkModel marks: PdfBookmarkModel { document: doc }
    function readOutline() {
        const m = marks, out = []
        const walk = (parent, level) => {
            for (let r = 0; r < m.rowCount(parent) && out.length < 5000; r++) {
                const i = m.index(r, 0, parent)
                // QPdfBookmarkModel::Role: Title, Level, Page, Location from Qt.UserRole
                const loc = m.data(i, 259)
                out.push({ title: String(m.data(i, 256) || "").trim(), level: level, page: m.data(i, 258),
                           y: loc ? Math.max(0, loc.y) : 0 })
                walk(i, level + 1)
            }
        }
        if (ready) walk(m.index(-1, -1), 0)
        outline = out.filter(o => o.page >= 0 && o.page < pageCount)
    }
    // A PdfDocument has no children: its watchers are properties
    readonly property Connections marksRead: Connections {
        target: doc.marks
        function onModelReset() { Qt.callLater(doc.readOutline) }
        function onRowsInserted() { Qt.callLater(doc.readOutline) }
    }
    readonly property var problem: !path || status !== PdfDocument.Error || (locked && !refused) ? null : explain(error)

    // A file URL for any path: # % ? and spaces taken as the name's own characters

    function open(p) {
        sizes = []; maxW = 0; maxH = 0; outline = []
        refused = false
        source = ""                            // the same file again is read again (a locked one asks once more)
        password = ""
        path = p
        source = FilePath.url(p)
    }
    // The same wrong one again changes nothing, so it goes through "" first: each answer is tried
    function unlock(pw) {
        if (pw === password) password = ""
        password = pw
    }

    function explain(e) {
        if (e === "file not found")
            return { title: "Can't find " + name, text: "It was moved or deleted after it was opened, or the path is wrong: " + path }
        if (e === "invalid file format")
            return { title: name + " doesn't open as a PDF", text: "It may be damaged, cut short in a download, or another kind of file with a .pdf name." }
        if (e === "incorrect password")
            return { title: name + " is locked", text: "It opens with its password. Open the file again to type it." }
        if (e === "unsupported security scheme")
            return { title: name + " is locked in a way Viewer can't open", text: "Its encryption is one that PDFium, Viewer's PDF reader, doesn't know." }
        return { title: "Can't open " + name, text: e || "PDFium gave no reason." }
    }

    onStatusChanged: () => {
        if (status !== PdfDocument.Ready) return
        const s = []
        let w = 0, h = 0
        for (let i = 0; i < pageCount; i++) {
            const p = pagePointSize(i)
            // A page PDFium can't size (a broken one) gets A4's, so the rest still lay out
            const one = p.width > 0 && p.height > 0 ? { w: p.width, h: p.height } : { w: 595, h: 842 }
            s.push(one)
            w = Math.max(w, one.w); h = Math.max(h, one.h)
        }
        maxW = w; maxH = h
        sizes = s
        Qt.callLater(readOutline)
    }
}
