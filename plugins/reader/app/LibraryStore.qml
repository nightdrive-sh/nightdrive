import QtQuick
import Quickshell
import Quickshell.Io

// The library's side of lib/reader.py (lib/books.py): the books and magazines in the folder, an EPUB's parts, a PDF's
// pages rendered at the height they are shown, and where each was left.
Item {
    id: s
    readonly property string helper: Quickshell.shellDir + "/../lib/reader.py"
    property var books: []          // [{ id, kind: book | magazine, format: epub | pdf, title, author, cover, pages, pos, progress, opened }]
    property string dir: ""
    property bool loaded: false
    signal partLoaded(var data)
    signal scanFailed()             // the library's list didn't come (BookDrop's note waits for it)     // { id, n, count, titles, opens, title, blocks }

    // One asked while a scan runs comes after it: that one may have begun before a drop's copies (BookDrop)
    property bool scanAgain: false
    function scan() { if (scanProc.running) scanAgain = true; else scanProc.running = true }
    Process {
        id: scanProc
        command: ["python3", s.helper, "library"]
        stdout: StdioCollector {
            onStreamFinished: {
                // Its list may lack what was copied meanwhile: the next one's is taken instead
                if (s.scanAgain) { s.scanAgain = false; againTimer.start(); return }
                let d
                try { d = JSON.parse(text) } catch (e) { console.warn("reader.py library: " + e); s.scanFailed(); return }
                s.books = d.books
                s.dir = d.dir
                s.loaded = true
            }
        }
    }
    // The process may still count as running while its output ends
    Timer { id: againTimer; interval: 50; onTriggered: if (scanProc.running) restart(); else scanProc.running = true }
    function book(id) { return books.find(b => b.id === id) || null }

    // An EPUB's part: the last one asked for wins
    property var wantPart: null
    function part(id, n) {
        wantPart = [id, String(n)]
        if (!partProc.running) { partProc.command = ["python3", s.helper, "chapter", id, String(n)]; partProc.running = true }
    }
    Process {
        id: partProc
        stdout: StdioCollector {
            onStreamFinished: {
                const asked = partProc.command.slice(3)
                let d = null
                try { d = JSON.parse(text) } catch (e) {}
                if (asked[0] === s.wantPart[0] && asked[1] === s.wantPart[1])
                    s.partLoaded(d || { id: asked[0], n: Number(asked[1]), count: 0, titles: [], blocks: [], error: "Couldn't read the book" })
                // Later: the process may still count as running while its output ends
                else Qt.callLater(s.part, s.wantPart[0], s.wantPart[1])
            }
        }
    }

    // A PDF's pages: what the view wants now (the spread it shows first, then the ones beside it), two at a time so
    // a turn is answered before pages it has left behind are done
    property var rendered: ({})     // "id:height:page": file
    property var wantPages: null    // { id, height, numbers }
    property string renderError: ""
    function bucket(h) { return Math.max(200, Math.min(4000, Math.ceil(h / 100) * 100)) }
    function key(id, height, n) { return id + ":" + bucket(height) + ":" + n }
    // A page whose file is gone (the cache's cleanup) is drawn again, once: a file that won't load isn't asked forever
    property var lostOnce: ({})
    function lost(k) {
        if (!rendered[k] || lostOnce[k]) return
        const l = Object.assign({}, lostOnce); l[k] = true; lostOnce = l
        const r = Object.assign({}, rendered); delete r[k]; rendered = r
        pump()
    }
    function render(id, height, numbers) { wantPages = { id: id, height: bucket(height), numbers: numbers }; pump() }
    function pump() {
        if (renderProc.running || !wantPages) return
        const w = wantPages
        const todo = w.numbers.filter(n => !rendered[w.id + ":" + w.height + ":" + n]).slice(0, 2)
        if (!todo.length) return
        renderProc.command = ["python3", s.helper, "pages", w.id, String(w.height)].concat(todo.map(String))
        renderProc.running = true
    }
    Process {
        id: renderProc
        stdout: StdioCollector {
            onStreamFinished: {
                let d = null
                try { d = JSON.parse(text) } catch (e) {}
                if (d) {
                    const r = Object.assign({}, s.rendered)
                    for (const n in d.pages) r[d.id + ":" + d.height + ":" + n] = d.pages[n]
                    s.rendered = r
                    s.renderError = d.error || ""
                    // A page that didn't render isn't asked for again and again
                    const failed = renderProc.command.slice(5).filter(n => !(n in d.pages))
                    if (failed.length && s.wantPages)
                        s.wantPages = Object.assign({}, s.wantPages, { numbers: s.wantPages.numbers.filter(n => failed.indexOf(String(n)) < 0) })
                } else {
                    s.renderError = "Couldn't render the pages"
                    s.wantPages = null      // no retrying a file that fails
                }
                Qt.callLater(s.pump)
            }
        }
    }

    // Where a book was left: written a moment after the last turn, and the library's list keeps it meanwhile
    property var pendingPos: null
    function remember(id, pos, progress) {
        pendingPos = [id, JSON.stringify(pos), String(progress)]
        books = books.map(b => b.id === id ? Object.assign({}, b, { pos: pos, progress: progress, opened: Date.now() / 1000 }) : b)
        posTimer.restart()
    }
    function flush() { if (pendingPos) { posTimer.stop(); writePos() } }
    // On quit: a Process would go with the window, so the place is written by a command of its own
    function flushDetached() {
        if (!pendingPos) return
        posTimer.stop()
        Quickshell.execDetached(["python3", s.helper, "position"].concat(pendingPos))
        pendingPos = null
    }
    function writePos() {
        if (posProc.running) { posTimer.restart(); return }
        posProc.command = ["python3", s.helper, "position"].concat(pendingPos)
        pendingPos = null
        posProc.running = true
    }
    Timer { id: posTimer; interval: 1500; onTriggered: s.writePos() }
    Process { id: posProc }
}
