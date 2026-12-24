import QtQuick
import qs
import qs.kit

// An article read like a magazine: its headline, picture and standfirst over the first page, the text in columns turned
// a page at a time (Pages.qml) with ← → or a swipe instead of scrolled. The list's pane beside the stories (preview,
// Front.qml, #5401) is one too, with Open where Back is: the same type in one column, scrolled (ArticleScroll.qml, #5408).
FocusScope {
    id: view
    required property QtObject c
    required property QtObject t
    required property var app
    property bool preview: false            // beside the list: no Back, an Open that shows it in the whole window
    signal back()
    signal expand()
    signal next(int d)                      // [ ] in the pane: the list's story before or after

    property var story: ({})
    property var blocks: []
    property bool loading: false
    property string error: ""
    readonly property alias pages: text.pages
    readonly property alias page: text.page
    readonly property var selectArea: preview ? scroller.selectArea : text.selectArea

    function show(st) {
        story = st
        if (resume && resume.id !== st.id) resume = null
        error = ""
        // The feed's summary at once, the text when lib/reader.py has it (often at once too: the fetch kept it)
        text.openAt(null)
        setBlocks(st.summary ? [{ t: "p", h: esc(st.summary) }] : [])
        loading = true
        text.goTo(0)
        scroller.toTop()
        app.store.article(st.id)
    }
    // A portrait picture cut to a strip across the top would lose what it shows: it goes in the column instead, after
    // the first paragraph, as tall as a column lets it be
    readonly property bool portrait: !!(story.image && story.image.w && story.image.h > story.image.w * 0.95)
    function withHero(list) {
        if (!portrait || text.beside) return list
        const i = list.findIndex(b => b.t === "p")
        const pic = { t: "img", path: story.image.path, iw: story.image.w, ih: story.image.h, cap: "" }
        return list.slice(0, i + 1).concat([pic], list.slice(i + 1))
    }
    property var given: []                  // the text's blocks without it
    function setBlocks(list) { given = list; blocks = withHero(list) }
    // At the left in a wide window (Pages.qml's beside), so out of the column there. A window made wider or narrower
    // keeps the line the page opened with, whose block's number moves by the picture's
    function moveHero() {
        const had = blocks.length, i = given.findIndex(b => b.t === "p") + 1
        const at = text.held || text.anchor()
        const now = withHero(given)
        if (now.length === had) return
        if (at && at.b >= i) text.openAt({ b: Math.max(0, at.b + now.length - had), start: at.start })
        blocks = now
    }
    function esc(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }
    Connections {
        target: view.app.store
        function onArticleLoaded(id, data) {
            if (id !== view.story.id) return
            view.loading = false
            view.error = data.error || ""
            // The text's bigger copy of the picture became the story's (lib/samepic.py, #5413): the top shows it now
            if (data.image && view.story.image && data.image.path !== view.story.image.path)
                view.story = Object.assign({}, view.story, { image: data.image })
            const at = view.resume
            view.resume = null
            if (data.blocks && data.blocks.length) {
                view.setBlocks(data.blocks)
                text.openAt(at && !view.preview ? { b: view.placeOf(at), start: at.start || 0 } : null)
                if (at && view.preview) scroller.toAnchor({ b: view.placeOf(at), dy: at.pic && view.heroAt < 0 ? 0 : at.dy || 0 })
            }
        }
    }
    // Where the text is, for the next start (ReaderPlace.qml, #5904): the line the page opens with, or how far the pane
    // is scrolled, by the text's own blocks, as the picture among them comes and goes with the window's width. Put in
    // resume before the story is shown, it opens there once its text has come; until then it is still the place
    property var resume: null
    readonly property int heroAt: blocks.length > given.length ? given.findIndex(b => b.t === "p") + 1 : -1
    // pic: the picture itself is at the top; without it, the text after it
    function placeOf(at) { return heroAt >= 0 && !at.pic && at.b >= heroAt ? at.b + 1 : at.b }
    function place() {
        if (resume || loading || !story.id) return resume
        const at = preview ? scroller.anchor() : text.held && text.held.b !== undefined ? text.held : text.anchor()
        return at ? Object.assign({}, at, { id: story.id, pic: at.b === heroAt, b: heroAt >= 0 && at.b > heroAt ? at.b - 1 : at.b }) : null
    }
    function turn(d) { text.turn(d) }

    // Read to its end: the last page in sight a moment, the text loaded (not the summary shown meanwhile, nor in its
    // place when the page didn't open: offline, the queue's very case), takes a story
    // out of Read later (#5399). The moment lets the pagination settle, which goes through a few passes, and a page
    // turned past at once doesn't count; a story of one page is read once it has been open that long.
    readonly property bool atEnd: !loading && !error && pages.length > 0 && page === pages.length - 1
    // Not in the list's pane: resting on a short story there while going through the queue isn't reading it
    onAtEndChanged: if (atEnd && story.later && !preview) endTimer.restart(); else endTimer.stop()
    onStoryChanged: endTimer.stop()
    Timer { id: endTimer; interval: 1500; onTriggered: if (view.atEnd && view.visible) view.app.finishedLater(view.story) }

    readonly property int toolbarH: 58
    readonly property int minutes: Math.max(1, Math.round((story.words || wordsHere) / 230))
    readonly property int wordsHere: blocks.reduce((n, b) => n + (b.t !== "img" && b.h ? b.h.replace(/<[^>]+>/g, " ").split(/\s+/).length : 0), 0)
    // The standfirst only when it says something the text doesn't open with
    readonly property bool standfirst: {
        const s = (story.summary || "").replace(/\W+/g, "").toLowerCase().slice(0, 60)
        const first = blocks.find(b => b.t === "p")
        const f = first ? first.h.replace(/<[^>]+>/g, "").replace(/\W+/g, "").toLowerCase().slice(0, 200) : ""
        return s.length > 20 && f.indexOf(s) < 0 && !loading
    }

    // The toolbar: back, the feed, and on the right read later, save and open in the browser
    Item {
        id: toolbar
        width: parent.width; height: view.toolbarH
        // Back as Tasks has it (TaskPageBar): a quiet pill, the chevron and where it goes back to (the source's name)
        AppButton {
            id: backButton
            visible: !view.preview
            x: 8; anchors.verticalCenter: parent.verticalCenter
            c: view.c; large: true; quiet: true
            glyph: "chevron-left"; glyphSize: 15
            label: view.app.sourceName
            maxWidth: 260
            tip: "Back to the list"; keys: "Esc  h"; tipAlign: "left"
            onClicked: view.back()
        }
        Text {
            anchors.left: view.preview ? parent.left : backButton.right; anchors.leftMargin: view.preview ? 20 : 12
            anchors.verticalCenter: parent.verticalCenter
            anchors.right: tools.left; anchors.rightMargin: 12
            textFormat: Text.PlainText; elide: Text.ElideRight
            // The page not read (or nothing on it read as the text): why, and the key to read it there instead
            text: view.loading ? "Loading the article…"
                  : view.error ? "Only the feed's summary: " + (/^no /.test(view.error) ? "the page had " + view.error
                                 : "the page didn't open (" + view.error + ")") + "  ·  o opens it" : ""
            font.family: c.font; font.pixelSize: Theme.size.small; color: c.dim
        }
        Row {
            id: tools
            anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            AppHeaderButton { visible: view.preview; c: view.c; glyph: "maximize-2"; tip: "Open in the whole window"; keys: "Enter"; tipAlign: "right"; onClicked: view.expand() }
            AppHeaderButton { c: view.c; glyph: "a-large-small"; tip: "Text size"; keys: "⌘+  ⌘−"; tipAlign: "right"; onClicked: view.app.textSize(view.t.scale >= 1.38 ? -9 : 1) }
            AppHeaderButton { c: view.c; glyph: view.story.later ? "clock-check" : "clock-plus"; glyphColor: view.story.later ? c.accent : c.dim; tip: view.story.later ? "In Read later" : "Read later"; keys: "a"; tipAlign: "right"; onClicked: view.app.toggleLater(view.story) }
            AppHeaderButton { c: view.c; glyph: view.story.saved ? "bookmark-check" : "bookmark"; glyphColor: view.story.saved ? c.accent : c.dim; tip: view.story.saved ? "Saved" : "Save"; keys: "s"; tipAlign: "right"; onClicked: view.app.toggleSaved(view.story) }
            AppHeaderButton { c: view.c; glyph: "external-link"; tip: "Open in the browser"; keys: "o"; tipAlign: "right"; onClicked: view.app.openLink(view.story) }
        }
    }

    Component {
        id: opening
        ArticleHero {
            c: view.c; t: view.t; app: view.app
            story: view.story; pageH: view.preview ? scroller.height : text.pageH; showStandfirst: view.standfirst
            minutes: view.minutes; showImage: !view.portrait && !beside; beside: !view.preview && text.beside
            sel: view.preview ? scroller.sel : text.sel
        }
    }
    Component {
        id: leadPicture
        ArticlePicture { image: view.story.image; pageH: text.pageH }
    }
    // In the window the pages; beside the list one column scrolled. Each gets the blocks only where it shows
    Pages {
        id: text
        visible: !view.preview
        y: view.toolbarH
        width: parent.width
        height: parent.height - view.toolbarH
        c: view.c; t: view.t; app: view.app
        blocks: view.preview ? [] : view.blocks
        loading: view.loading
        footer: pages.length > 1
        hero: view.preview ? null : opening
        story: view.story
        picture: !view.preview && view.story.image && view.story.image.w ? leadPicture : null
        onBesideChanged: view.moveHero()
        // The text ends clear of the line under it, as a book's does (#5463, #5663); a line less in one column, whose
        // first page has only a few lines under the opening
        bottomRoom: (perPage > 1 ? 2 : 1) * view.t.bodyLine
    }
    ArticleScroll {
        id: scroller
        visible: view.preview
        y: view.toolbarH
        width: parent.width
        height: parent.height - view.toolbarH
        c: view.c; t: view.t; app: view.app
        blocks: view.preview ? view.blocks : []
        hero: view.preview ? opening : null
        story: view.story
    }

    // Its keys, for ReaderKeys.qml. ← on the first page goes back to the list, as h and Esc do; a held one stops at the
    // first page. Beside the list (preview) the column scrolls: ↓ ↑ j k a little, Space ⇧Space PgDn PgUp a screen; ← back
    // to the list, ⏎ the whole window, [ ] the list's story before or after
    function forth(d) { if (preview) scroller.screens(d); else turn(d) }
    function goLeft(e) { if (!preview && text.page > 0) turn(-1); else if (!e.isAutoRepeat) back() }
    function other(d) { if (preview) next(d); else app.openNext(d) }
    readonly property var does: Object.assign({
        move: d => { if (preview) scroller.lines(d); else turn(d) },
        ends: last => { if (!preview) text.goTo(last ? pages.length - 1 : 0); else if (last) scroller.toEnd(); else scroller.toTop() },
        open: (row, i, t) => { if (t === "o") app.openLink(story); else if (preview && t === "⏎") expand() },
        back: () => back(),
        close: () => back()
    }, !preview ? {} : {
        // Only ⌘⌫ removes the list's feed from here, not a d meant for the story
        "delete": (rows, t) => { if (t === "⌘⌫") app.askRemove(app.source) }
    })
    readonly property var own: Object.assign({
        "→": () => { if (!preview) turn(1) }, "←": e => goLeft(e), "⌫": () => back(),
        PgDn: () => forth(1), Space: () => forth(1), PgUp: () => forth(-1), "⇧Space": () => forth(-1),
        "]": () => other(1), "[": () => other(-1),
        s: () => app.toggleSaved(story), a: () => app.toggleLater(story)
    }, !preview ? {} : {
        "⇧F": () => app.setting("layout", "front"), "⇧L": () => app.setting("layout", "list")
    })
    readonly property var repeats: ["[", "]"]
}
