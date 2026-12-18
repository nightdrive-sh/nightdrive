import QtQuick
import qs
import qs.kit

// A book (an EPUB) read a part at a time in the same columns as an article (Pages.qml): a chapter opens with its name
// (ChapterHero.qml), the last page turns on to the next part and the first back to the one before. Where the reader is
// (the part and the line the page opens with) is kept for the book, so it opens there next time.
FocusScope {
    id: view
    required property QtObject c
    required property QtObject t
    required property var app
    required property var library          // LibraryStore.qml
    signal back()

    property var book: ({})
    property var part: ({ n: 0, count: 0, titles: [], opens: [], title: "" })
    property var blocks: []
    property bool loading: false
    property string error: ""
    property var wantAt: null               // where the part asked for opens: a line, its end, or its start
    readonly property alias pages: text.pages
    readonly property alias page: text.page
    readonly property bool opens: !!(part.opens && part.opens[part.n]) && !!part.title

    function open(b) {
        book = b
        part = { n: 0, count: 0, titles: [], opens: [], title: "" }
        blocks = []
        const pos = b.pos || {}
        load(pos.part || 0, pos.b !== undefined ? { b: pos.b, start: pos.start || 0 } : null)
    }
    function load(n, at) {
        if (n < 0 || (part.count && n >= part.count)) return
        wantAt = at
        loading = true
        library.part(book.id, n)
    }
    Connections {
        target: view.library
        function onPartLoaded(d) {
            if (d.id !== view.book.id) return
            view.loading = false
            view.error = d.error || ""
            text.openAt(view.wantAt)
            view.part = d
            view.blocks = d.blocks || []
        }
    }
    function turn(d) { text.turn(d) }
    // [ ]: the chapter before or after (a part that opens one: a long chapter comes in several parts)
    function chapter(d) {
        let n = part.n + d
        while (n > 0 && n < part.count - 1 && !(part.opens[n] && part.titles[n])) n += d
        load(n, null)
    }
    function close() { keep(); library.flush(); back() }

    // Where the reader is, a moment after each turn and after a new part is laid out
    readonly property real progress: part.count ? (part.n + (pages.length ? (page + 1) / pages.length : 0)) / part.count : 0
    function keep() {
        if (!book.id || loading || !part.count) return
        const a = text.anchor() || {}
        library.remember(book.id, { part: part.n, b: a.b || 0, start: a.start || 0 }, progress)
    }
    Timer { id: keepTimer; interval: 400; onTriggered: view.keep() }

    readonly property int toolbarH: 58
    Item {
        id: toolbar
        width: parent.width; height: view.toolbarH
        // Back as Tasks has it (TaskPageBar): a quiet pill, the chevron and where it goes back to (the source's name)
        AppButton {
            id: backButton
            x: 8; anchors.verticalCenter: parent.verticalCenter
            c: view.c; large: true; quiet: true
            glyph: "chevron-left"; glyphSize: 15
            label: view.app.sourceName
            maxWidth: 260
            tip: "Back to the shelf"; keys: "Esc  h"; tipAlign: "left"
            onClicked: view.close()
        }
        Text {
            anchors.left: backButton.right; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter
            anchors.right: tools.left; anchors.rightMargin: 12
            textFormat: Text.PlainText; elide: Text.ElideRight
            text: [view.book.title, view.book.author].filter(x => x).join("  ·  ")
                  + (view.error ? "   ·   " + view.error : view.loading && !view.blocks.length ? "   ·   opening…" : "")
            font.family: c.font; font.pixelSize: Theme.size.small; color: c.dim
        }
        Row {
            id: tools
            anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter
            spacing: 4
            AppIconButton { c: view.c; glyph: "a-large-small"; glyphSize: 15; tip: "Text size"; keys: "⌘+  ⌘−"; tipAlign: "right"; onClicked: view.app.textSize(view.t.scale >= 1.38 ? -9 : 1) }
            AppIconButton { c: view.c; glyph: "table-of-contents"; glyphSize: 15; tip: "Contents"; keys: "t"; tipAlign: "right"; onClicked: view.app.openContents() }
        }
    }

    readonly property var selectArea: text.selectArea
    Pages {
        id: text
        y: view.toolbarH
        width: parent.width
        height: parent.height - view.toolbarH
        c: view.c; t: view.t; app: view.app
        blocks: view.blocks
        loading: view.loading
        dropCaps: view.opens
        imageMax: 0.92                      // a book's pictures are its own: a cover, a map, as large as a column lets them
        hasBefore: view.part.n > 0
        hasAfter: view.part.n < view.part.count - 1
        hero: view.opens ? chapterHero : null
        footerText: [view.part.title || "", pages.length > 1 ? (page + 1) + " / " + pages.length : ""].filter(x => x).join("   ·   ")
        oneColumn: view.blocks.length > 0 && view.blocks.every(b => b.t === "img")
        progress: view.progress
        bottomRoom: 2 * view.t.bodyLine     // two of the body's lines, so it grows with Aa (#5463)
        onRanOut: d => view.load(view.part.n + d, d < 0 ? { end: true } : null)
        onTurned: keepTimer.restart()
        onPagesChanged: keepTimer.restart()
    }
    Component {
        id: chapterHero
        ChapterHero {
            c: view.c; t: view.t
            book: view.book.title || ""
            title: view.part.title || ""
            titlePage: view.blocks.length === 0
            pageH: text.pageH
            sel: text.sel
        }
    }

    Keys.onPressed: e => {
        const k = e.key, shift = e.modifiers & Qt.ShiftModifier
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) return
        view.app.look.moved(e)
        if (k === Qt.Key_Right || k === Qt.Key_PageDown || k === Qt.Key_Down || k === Qt.Key_J || (k === Qt.Key_Space && !shift)) turn(1)
        // ← on the book's first page goes back to the shelf, as h and Esc do; a held one stops there
        else if (k === Qt.Key_Left && text.page === 0 && view.part.n === 0) { if (!e.isAutoRepeat) close() }
        else if (k === Qt.Key_Left || k === Qt.Key_PageUp || k === Qt.Key_Up || k === Qt.Key_K || (k === Qt.Key_Space && shift)) turn(-1)
        else if (k === Qt.Key_Home) text.goTo(0)
        else if (k === Qt.Key_End) text.goTo(pages.length - 1)
        else if (k === Qt.Key_BracketRight) chapter(1)
        else if (k === Qt.Key_BracketLeft) chapter(-1)
        else if (k === Qt.Key_T) app.openContents()
        else if (k === Qt.Key_Escape || k === Qt.Key_Backspace || k === Qt.Key_H) close()
        else { app.windowKey(e); return }
        e.accepted = true
    }
}
