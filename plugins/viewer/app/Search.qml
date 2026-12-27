import QtQuick
import QtQuick.Pdf

// The search in the document's text (⌘F, /). Qt's model searches a page each 100 ms (a 300-page book took half a
// minute), so the pages are asked here instead, as many as fit in 12 ms at a time, from the page in sight on and then
// from the start: ~2 ms a page. The first match shown is the first from the page in sight on, as soon as it is found;
// with none after it, the first from the start. step(1) and step(-1) (⏎ ⇧⏎, n ⇧N) go round the matches. `moved()` asks
// the pages to bring the current match into sight; each page draws its own matches (PageSlot.qml).
PdfSearchModel {
    id: s
    property string query: ""
    property bool landed: false             // a match is current (the bar shows "3 / 12" then, not only "12")
    property int fromPage: 0                // where the search started: the page in sight
    // How many are found so far: the model's rows (its count property isn't in QML's 6.8 revision this Qt exports)
    property int found: 0
    readonly property int shown: landed && found > 0 ? currentResult + 1 : 0
    signal moved()

    searchString: query

    // A new search from page p, or the same words again
    function find(q, p) {
        if (q === query) return
        landed = false
        fromPage = Math.max(0, p)
        asked = 0
        query = q
    }
    function pageOf(r) { return data(index(r, 0), 256) }   // QPdfSearchModel::Role::Page (Qt.UserRole)

    // The pages asked so far, from fromPage on, round to the one before it
    property int asked: 0
    readonly property int pages: document ? document.pageCount : 0
    readonly property bool searching: query !== "" && asked < pages
    readonly property bool wrapped: asked >= pages - fromPage       // past the last page: those before fromPage now
    readonly property Timer pump: Timer {
        interval: 1; repeat: true
        running: s.searching
        onTriggered: {
            const t = Date.now()
            while (s.asked < s.pages && Date.now() - t < 12) s.boundingPolygonsOnPage((s.fromPage + s.asked++) % s.pages)
            if (!s.searching && !s.landed) s.land(true)
        }
    }

    // The first match on page fromPage or after it; once the pages after it are all asked, the first from the start
    function land(wrap) {
        if (!query || found < 1) return
        if (pageOf(found - 1) < fromPage && !wrap && !wrapped) return   // the rows are in page order
        let r = -1
        for (let i = 0; i < found; i++) if (pageOf(i) >= fromPage) { r = i; break }
        if (r < 0 && !wrap && !wrapped) return
        landed = true
        show(Math.max(0, r))
    }
    function step(d) {
        if (!query || found < 1) return
        if (!landed) { land(true); return }
        show((currentResult + d + found) % found)
    }
    // Qt moves currentPage (where the current match is drawn) only when currentResult changes: the first match of a new
    // search is often result 0 again, so the page is set too
    property bool showing: false
    function show(r) {
        showing = true
        currentResult = r
        currentPage = pageOf(r)
        showing = false
        moved()
    }
    // Fedora 45's QtPdf (6.140) sets it to 0 itself as a new search resets the model, after the handlers here: by then the
    // pages in sight have asked for their matches and one is shown. It is found again
    onCurrentResultChanged: if (landed && !showing) { landed = false; land(false) }

    function recount() {
        found = rowCount()
        if (!landed) land(false)
    }
    onRowsInserted: recount()
    onRowsRemoved: recount()
    onModelReset: recount()
}
