import QtQuick
import Quickshell
import Quickshell.Io
import qs

// EPUBs, PDFs or a folder of them dropped on the window: copied into the library (lib/addbooks.py, `reader add-books`),
// the originals left where they were. While a drag is over the window a card says so; after the drop a note says what
// was added and skipped, the library is read again, and one book dropped opens.
Item {
    id: drop
    required property QtObject c
    required property var library       // LibraryStore
    required property var toast         // AppToast
    property bool hinting: false        // the card without a drag: a test's picture of it (IpcHandler dropHint)
    signal added(string openId, string kind)   // the book to open ("" for none), and where the added ones went

    DropArea {
        id: area
        anchors.fill: parent
        keys: ["text/uri-list"]
        onDropped: e => drop.take(e)
    }

    function take(e) {
        let paths
        // A name that isn't UTF-8 doesn't decode: said, rather than a drop that does nothing
        try { paths = (e.urls || []).map(u => u.toString()).filter(u => u.startsWith("file://"))
                                    .map(u => decodeURIComponent(u.slice(7))) }
        catch (err) { toast.show("Couldn't read the dropped files' names", { danger: true }); return }
        if (!paths.length) { toast.show("Only files can be added: download the book first", { danger: true }); return }
        e.accept(Qt.CopyAction)         // never a move: the files stay where they were
        add(paths)
    }
    // Also a test's way in (IpcHandler addBooks): no drag in testwin
    function add(paths) {
        if (proc.running) { toast.show("Still adding the last ones", { danger: true }); return }
        proc.single = paths.length === 1 && /\.(epub|pdf)$/i.test(paths[0])
        proc.command = ["python3", drop.library.helper, "add-books"].concat(paths)
        toast.show("Adding…", { busy: true })
        proc.running = true
    }

    // "3 books and 1 magazine added", "2 already in the library", "1 other file left out": the kinds as the library,
    // read again, sorted them (an added one it hasn't listed counts as a book)
    function said(d) {
        const n = (k, one, many) => k + " " + (k === 1 ? one : many)
        const parts = []
        const mags = d.added.filter(b => (drop.library.book(b.id) || {}).kind === "magazine").length
        const bks = d.added.length - mags
        if (d.added.length) parts.push([bks ? n(bks, "book", "books") : "", mags ? n(mags, "magazine", "magazines") : ""]
                                       .filter(x => x).join(" and ") + " added")
        if (d.same.length) parts.push(d.same.length + " already in the library")
        if (d.failed.length) parts.push(d.failed.length + " didn't copy (" + d.failed[0].error + ")")
        if (d.ignored) parts.push(n(d.ignored, "other file", "other files") + " left out")
        return parts.length ? parts.join(", ") : "No EPUBs or PDFs there"
    }

    Process {
        id: proc
        property bool single: false
        stdout: StdioCollector {
            onStreamFinished: {
                let d = null
                try { d = JSON.parse(text) } catch (e) {}
                if (!d) { drop.toast.show("Couldn't add them to the library", { danger: true }); return }
                const one = proc.single ? (d.added[0] || d.same[0]) : null
                drop.pending = { open: one ? one.id : "", ids: d.added.map(b => b.id), d: d }
                drop.library.scan()
            }
        }
    }
    // Once the library has been read again: the dropped book, or the shelf the new ones went to
    property var pending: null
    Connections {
        target: drop.library
        // The copies are made; only the list didn't come: the note says what was added all the same
        function onScanFailed() {
            const p = drop.pending
            if (!p) return
            drop.pending = null
            drop.toast.show(drop.said(p.d), { danger: !p.d.added.length && !p.d.same.length })
        }
        function onBooksChanged() {
            const p = drop.pending
            if (!p) return
            drop.pending = null
            drop.toast.show(drop.said(p.d), { danger: !p.d.added.length && !p.d.same.length })
            const first = drop.library.book(p.open || p.ids[0] || "")
            drop.added(p.open && first ? first.id : "", first ? first.kind : "")
        }
    }

    // The card over the window while files are dragged on it (as Forge's)
    Rectangle {
        anchors.fill: parent; anchors.margins: 8
        visible: area.containsDrag || drop.hinting
        radius: 14
        // Near solid: the page's own empty-state words showed through a lighter one
        color: Qt.rgba(drop.c.solid.r, drop.c.solid.g, drop.c.solid.b, 0.97)
        border.width: 2; border.color: drop.c.primary
        Column {
            anchors.centerIn: parent
            spacing: 8
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                textFormat: Text.PlainText
                text: Icons.g("book-down")
                font.family: Icons.familyMedium; font.pixelSize: 40
                color: drop.c.primary
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Add to the library"
                font.family: drop.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
                color: drop.c.title
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "EPUBs and PDFs are copied into " + (drop.library.dir || "~/Documents/Books").replace(Quickshell.env("HOME"), "~")
                font.family: drop.c.font; font.pixelSize: Theme.size.body
                color: drop.c.dim
            }
        }
    }
}
