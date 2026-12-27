//@ pragma Env QSG_USE_SIMPLE_ANIMATION_DRIVER=1
// Animations advance by the clock, not a fixed step a frame (#5535): after the window rests, Qt's threaded render loop
// draws the first two or three frames of a page turn at once, as the first swaps don't wait for the screen, and with
// its step a frame the turn jumped a fifth of the way in the first frame seen. By the clock it starts from rest.
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "ReadMarks.js" as ReadMarks
import "FeedOrder.js" as FeedOrder

// Nightdrive Reader: feeds read like a magazine, and the books and magazines of a folder. The sidebar has New (the
// unread stories of the last days, the most important first: lib/rank.py), Read later (a queue: a story leaves it once read to its end), Saved, the feeds, and the library's Books and
// Magazines. A source opens as a front page turned a page at a time (Front.qml) and a story as an article in columns
// (ArticleView.qml); the library as a shelf (Library.qml), a book set in the same columns a part at a time
// (BookView.qml), a magazine as its own pages (PdfView.qml). lib/reader.py does the work.
ShellRoot {
    id: shell
    FloatingWindow {
        id: win
        title: "Reader"
        implicitWidth: 1280
        implicitHeight: 860
        color: c.bg
        onClosed: win.quit(true)

        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as the other apps' (#5898)
        Type { id: type; scale: win.settings.scale || 1.0 }
        KeyHelp { id: keyHelp }
        FrontKeys { id: frontKeys; app: win; front: front; held: keys.held }
        readonly property QtObject look: c
        readonly property alias store: store

        IpcHandler {
            target: "reader"
            function refresh(): void { win.refresh() }
            function reload(): void { store.load() }      // a mark from `reader later`: the view again, no fetch
            function fetch(): void { store.fetch() }
            function add(url: string): void { addPanel.open(false); addPanel.fill(url) }
            function openSettings(): void { win.openFeeds() }
            function source(i: int): void { win.pickSource(i) }
            // A key on the Feeds page, as its handler takes it ("j", "s", "Delete", "Escape"): a test's keys offscreen
            function feedsKey(name: string): void {
                const named = { Return: Qt.Key_Return, Escape: Qt.Key_Escape, Delete: Qt.Key_Delete, Down: Qt.Key_Down, Up: Qt.Key_Up }
                const k = named[name] || (name.length === 1 ? name.toUpperCase().charCodeAt(0) : 0)
                keys.pressed({ key: k, text: name.length === 1 ? name : "", modifiers: Qt.NoModifier, accepted: false, isAutoRepeat: false })
            }
            // A key where the keys are, the sidebar or the front page ("h", "Left"), as its handler takes it: a test's.
            // "held j": the repeat of one held down
            function key(what: string): void {
                const name = what.replace("held ", "")
                const named = { Return: Qt.Key_Return, Escape: Qt.Key_Escape, Left: Qt.Key_Left, Right: Qt.Key_Right, Down: Qt.Key_Down, Up: Qt.Key_Up, Tab: Qt.Key_Tab }
                const e = { key: named[name] || name.toUpperCase().charCodeAt(0), text: named[name] ? "" : name, modifiers: /^[A-Z]$/.test(name) ? Qt.ShiftModifier : Qt.NoModifier, accepted: false, isAutoRepeat: name !== what }
                keys.pressed(e)
            }
            // Where the keys are, and on what: the sidebar's row, the front page's page and story
            function place(): string {
                return JSON.stringify({ side: win.sideKeyed, front: front.focus, sheet: sheet.shown, source: win.sourceName, page: front.page, pages: front.pages.length,
                                        current: front.current, list: front.listMode, unread: win.stories.filter(s => !s.read).length })
            }
            function layout(list: bool): void { win.setting("layout", list ? "list" : "front") }
            function sidebar(on: bool): void { win.sidebarChoice = on }
            // The open question's answer (ConfirmPanel), as Return or Esc gives it
            function answer(ok: bool): void { if (confirm.visible) confirm.answered(ok) }
            // The sidebar's feeds and how many are behind More, and the Feeds page's: a test's look at them (#5457)
            function feeds(): string {
                return JSON.stringify({ sidebar: win.sideFeeds.ids.map(id => win.feedName(id)), more: win.sideFeeds.left,
                                        page: win.feedsPage, all: win.feedList.map(f => f.title),
                                        current: feedsView.current, picked: win.feedName(feedsView.currentId), asking: confirm.visible ? confirm.question + " " + confirm.detail : "", marked: feedsView.markedIds.map(id => win.feedName(id)),
                                        source: win.sourceName, fromFeeds: win.fromFeeds })
            }
            function openStory(i: int): void { win.open(i) }
            // Claude's reader_open (#5548, bin/reader open-story): a story by its id; closeId is its undo
            function openId(id: string): void { win.openId(id, false) }
            function closeId(id: string): void { if (win.reading && win.reading.id === id) win.closeAll() }
            function rename(i: int): void { win.askRename(i) }
            // A feed's right-click menu, by the sidebar (a test's way to it: testwin has no right click)
            function feedMenu(i: int): void { win.feedMenu(i, content, Qt.point(120, 200)) }
            // A story's right-click menu, at the front page's middle (the same); its rows' names come back
            function storyMenu(i: int): string { return win.storyMenu(i, front, Qt.point(front.width / 2, front.height / 3)) }
            function openBook(i: int): void { win.openBook(win.shelf[i]) }
            // Files as a drop gives them (testwin has no drag): paths split by newlines; and the library read again
            function addBooks(paths: string): void { bookDrop.add(paths.split("\n").filter(p => p)) }
            function rescan(): void { library.scan() }
            function dropHint(on: bool): void { bookDrop.hinting = on }
            // What the window shows now: the shelf's titles, the book open, the note (a test's look)
            function shown(): string {
                return JSON.stringify({ source: win.sourceName, shelf: win.shelf.map(b => b.title),
                                        book: win.book ? win.book.title : "", toast: toast.text })
            }
            function turn(d: int): void { win.turn(d) }
            function back(): void { win.closeAll() }
            // The text's mouse for a test (testwin has no mouse; SelectArea.qml): a drag from one place in the window
            // to another returns what it selected, a click the link it opened, a double click the word
            function selectDrag(x1: real, y1: real, x2: real, y2: real): string {
                return win.pointer(x1, y1, a => { a.pressAt(a.p.x, a.p.y, false); const q = a.mapFromItem(null, x2, y2)
                                                  a.moveTo((a.p.x + q.x) / 2, (a.p.y + q.y) / 2); a.moveTo(q.x, q.y)
                                                  a.releaseAt(q.x, q.y); return a.sel.selectedText })
            }
            function click(x: real, y: real): string {
                return win.pointer(x, y, a => { a.pressAt(a.p.x, a.p.y, false); return a.releaseAt(a.p.x, a.p.y) })
            }
            function doubleClick(x: real, y: real): string {
                return win.pointer(x, y, a => { a.pressAt(a.p.x, a.p.y, false); a.releaseAt(a.p.x, a.p.y)
                                                a.pressAt(a.p.x, a.p.y, false); a.doubleAt(a.p.x, a.p.y)
                                                a.releaseAt(a.p.x, a.p.y); return a.sel.selectedText })
            }
            // A right click on the text: its menu opens, and the rows' names come back ("" when none opened)
            function textMenu(x: real, y: real): string { return win.pointer(x, y, a => a.menuAt(a.p.x, a.p.y)) }
        }
        // `reader quit` and `restart` (the kit's app.sh) ask this first: the book's place is written before it goes,
        // where `qs kill` would lose the last turns (LibraryStore writes a place 1.5 s after a turn)
        IpcHandler { target: "leave"; function quit(): void { win.quit(false) } }

        // Settings: the text size; kept in ~/.config/reader/settings.json (lib/books.py reads its "library" there)
        // The user edits it by hand too: it is read again when it changes, and one that doesn't parse isn't written over
        property var settings: ({ scale: 1.0 })
        property bool settingsBroken: false
        FileView {
            id: settingsFile
            path: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/reader/settings.json"
            printErrors: false
            watchChanges: true
            onFileChanged: reload()
            onLoaded: {
                try { win.settings = Object.assign({ scale: 1.0 }, JSON.parse(text())); win.settingsBroken = false }
                catch (e) { win.settingsBroken = true; console.warn("reader: settings.json doesn't parse, not written: " + e) }
            }
        }
        function setting(key, value) {
            const s = Object.assign({}, settings); s[key] = value; settings = s
            if (!settingsBroken) settingsFile.setText(JSON.stringify(s, null, 2) + "\n")
        }
        // A book's place, written a moment after a turn, is written before the window goes. own: the user closed it, and
        // the next start has nothing open; asked to leave (a restart), it comes back to where it was (ReaderPlace.qml)
        function quit(own) {
            if (own) lastPlace.close(); else lastPlace.leave()
            if (book) (book.format === "pdf" ? pdfView : bookView).keep()
            library.flushDetached()
            Qt.quit()
        }
        function textSize(d) { if (d > 0) type.bigger(); else type.smaller(); setting("scale", type.scale) }

        Store {
            id: store
            // The feeds' order is taken here, not bound: a story read doesn't move its feed in the sidebar meanwhile
            onReloaded: { win.feedOrder = FeedOrder.order(store.feeds); win.filter(); lastPlace.putBack(); win.openPending() }
            onAdded: feed => { win.wantFeed = feed.id }
        }
        LibraryStore { id: library; onBooksChanged: Qt.callLater(win.filter) }   // once the sidebar's rows have them
        property string wantFeed: ""        // a feed just added: its front page once the view has it
        // At start, what was fetched last shows at once and a fetch runs; then every FETCH_MINUTES while open
        readonly property int fetchMinutes: 30
        Component.onCompleted: { store.load(); store.fetch(); library.scan(); front.forceActiveFocus() }
        Timer { interval: win.fetchMinutes * 60000; running: true; repeat: true; onTriggered: store.fetch() }
        function refresh() { store.fetch(); library.scan() }

        // The sidebar's rows: New, Read later, Saved, the feeds, then the library's Books (always: it says where they go) and
        // Magazines (once there are any)
        readonly property var books: library.books.filter(b => b.kind !== "magazine")
        readonly property var magazines: library.books.filter(b => b.kind === "magazine")
        readonly property var sources: {
            const rows = [{ kind: "new", key: "new", name: "New", glyph: "newspaper", count: newCount },
                          { kind: "later", key: "later", name: "Read later", glyph: "clock", count: laterCount },
                          { kind: "saved", key: "saved", name: "Saved", glyph: "bookmark", count: savedCount }]
            for (const f of store.feeds)
                rows.push({ kind: "feed", key: f.id, id: f.id, name: f.title, glyph: f.error ? "circle-alert" : "rss",
                            count: f.error ? "!" : f.unread || "", error: f.error })
            rows.push({ kind: "books", key: "books", name: "Books", glyph: "library-big", count: "" })
            if (magazines.length) rows.push({ kind: "magazines", key: "magazines", name: "Magazines", glyph: "book-image", count: "" })
            return rows
        }
        property int newCount: 0
        property int savedCount: 0
        property int laterCount: 0
        property int source: 0
        // The source by its key: a feed added or removed moves the rows after it, and the window stays on its own
        property string sourceKey: "new"
        onSourceChanged: sourceKey = (sources[source] || {}).key || sourceKey
        onSourcesChanged: {
            const at = sources.findIndex(s => s.key === sourceKey)
            if (at !== source) { source = at >= 0 ? at : 0; Qt.callLater(filter) }
        }
        function sourceOf(id) { return sources.findIndex(s => s.key === id) }

        // The feeds in the sidebar's order (FeedOrder.js, #5457): the sidebar shows a few, the Feeds page all of them
        property var feedOrder: []
        readonly property var feedList: {
            const by = {}
            for (const f of store.feeds) by[f.id] = f
            const list = feedOrder.filter(id => by[id]).map(id => by[id])
            return list.concat(store.feeds.filter(f => feedOrder.indexOf(f.id) < 0))   // one added since the order
        }
        readonly property var sideFeeds: FeedOrder.sidebar(feedList.map(f => f.id), sourceKind === "feed" ? sourceKey : "")
        // The sidebar's rows as 1–9 and Ctrl ↑ ↓ go through them: sources' indexes, "more" for More (the Feeds page)
        readonly property var sideOrder: {
            const at = key => sources.findIndex(s => s.key === key)
            return [at("new"), at("later"), at("saved")].concat(sideFeeds.ids.map(at), store.feeds.length ? ["more"] : [],
                                                                [at("books"), at("magazines")]).filter(i => i === "more" || i >= 0)
        }
        function pickRow(i) { if (i === "more") openFeeds(); else if (i !== undefined) pickSource(i) }
        // The row at i of sideOrder from the sidebar: its page beside it at once, and the keys stay there
        function pickBeside(i) { pickRow(sideOrder[i]); sidebar.forceActiveFocus() }
        // The Feeds page over the source, which stays picked below it: h ← go back to it
        property bool feedsPage: false
        property bool fromFeeds: false      // the feed open came from the page: Esc goes back there
        function openFeeds() {
            lastPlace.drop()
            const from = fromFeeds && sourceKind === "feed" ? sourceKey : ""
            reading = null; if (book) book = null
            feedsPage = true; fromFeeds = false
            feedsView.show(from)
            feedsView.forceActiveFocus()
        }
        function leaveFeeds() { feedsPage = false; fromFeeds = false; refocus() }
        function openFeed(id) { pickSource(sourceOf(id)); fromFeeds = true }
        // The sidebar's keys (ReaderSidebar.qml, #5664): ← h come here from the page's left edge, unless it is hidden
        readonly property bool sideKeyed: sidebar.focus
        property bool backToSide: false     // a panel opened from the sidebar gives the keys back to it
        function toSide() { if (sidebarShown) sidebar.forceActiveFocus() }
        onSidebarShownChanged: if (!sidebarShown && sideKeyed) refocus()
        function refocus() {
            const side = backToSide && sidebarShown
            backToSide = false
            if (side) sidebar.forceActiveFocus()
            else if (feedsPage) feedsView.forceActiveFocus()
            else if (reading) article.forceActiveFocus()
            else if (book) (book.format === "pdf" ? pdfView : bookView).forceActiveFocus()
            else if (shelving) shelfView.forceActiveFocus()
            else front.forceActiveFocus()
        }
        readonly property string sourceKind: (sources[source] || {}).kind || "new"
        readonly property string sourceName: (sources[source] || {}).name || ""     // an open story's or book's Back says it
        readonly property bool shelving: sourceKind === "books" || sourceKind === "magazines"
        property var stories: []            // the source's, in the order its front page shows them
        property var readNow: ({})          // {id: its score then}, read in this session: they stay on New where they were, dimmed
        // The shelf's books: the ones being read first, the last opened first; then the newest files
        readonly property var shelf: (sourceKind === "magazines" ? magazines : books).slice().sort((a, b) =>
            ((b.progress > 0 && b.progress < 0.995) - (a.progress > 0 && a.progress < 0.995)) || (b.opened || 0) - (a.opened || 0) || b.added - a.added)

        function feedName(id) {
            const f = store.feeds.find(x => x.id === id)
            return f ? f.title : ""
        }
        // A story's time on its card: 40 min, 3 h, yesterday, the day (Regional, the user's way)
        function ago(t) { return t ? Regional.age(new Date(t * 1000)) : "" }

        function filter() {
            const items = store.items
            newCount = ReadMarks.newCount(items)
            savedCount = items.filter(x => x.saved).length
            laterCount = items.filter(x => x.later).length
            if (wantFeed) {
                const i = sources.findIndex(s => s.key === wantFeed)
                if (i >= 0) source = i
                wantFeed = ""
            }
            source = Math.min(source, sources.length - 1)
            const s = sources[source]
            let list = []
            if (s.kind === "new") list = items.filter(x => x.score > 0 || readNow[x.id]).sort((a, b) => (b.score || readNow[b.id]) - (a.score || readNow[a.id]))
            else if (s.kind === "saved") list = items.filter(x => x.saved)
            // Read later: the newest put there first, as the queue grows at its top (#5399)
            else if (s.kind === "later") list = items.filter(x => x.later).sort((a, b) => b.later - a.later)
            else if (s.kind === "feed") list = items.filter(x => x.feed === s.id)
            stories = list.map(x => readNow[x.id] ? Object.assign({}, x, { read: true }) : x)
            // The story open keeps its place for [ ]: a story read elsewhere (Companion, #5420) left New meanwhile
            if (reading) { const at = stories.findIndex(x => x.id === reading.id); if (at >= 0) readingIndex = at }
        }
        function pickSource(i) {
            if (i < 0 || i >= sources.length) return
            lastPlace.drop()
            closeAll()
            feedsPage = false; fromFeeds = false
            source = i
            readNow = ({})
            filter()
            if (shelving) { library.scan(); shelfView.current = 0; shelfView.forceActiveFocus() }
            else { front.first(); front.takeKeys() }       // the list, not the story beside it
        }
        // Under a source's name only what isn't elsewhere (#5669): the counts are in the sidebar
        readonly property string subtitle: {
            const s = sources[source] || {}
            return s.kind === "feed" && s.error ? "Didn't load: " + s.error : ""
        }

        // Reading: a story open as an article over the front page, or a book or magazine over the shelf
        property var reading: null
        property int readingIndex: -1
        property var book: null
        function open(i) {
            const st = stories[i]
            if (!st) return
            lastPlace.drop()
            reading = st
            readingIndex = i
            front.current = i
            markRead(st, true)
            article.show(st)
            article.forceActiveFocus()
        }
        // The article open as Reader went, at its line (at, ReaderPlace.qml): not read once more. One no longer in the
        // source's list (read to its end in Read later) goes on with [ ] from where it was, row
        function reopen(st, at, row) {
            const i = stories.findIndex(x => x.id === st.id)
            reading = i >= 0 ? stories[i] : st
            readingIndex = i >= 0 ? i : Math.min(row, stories.length) - 1
            article.resume = at || null
            article.show(reading)
        }
        // Opened, or picked in the list beside the story's pane (Front.qml): read, and it stays on New dimmed. Only an
        // open counts for its feed in New's ranking (`opened`); a pick, where the keyboard merely rests, is `seen`.
        // New's count and the feed's go down at once (#5439): the store's items and feeds take the read as the next
        // view will give them, so a filter() meanwhile keeps it
        function markRead(st, opened) {
            if (!st.read) {
                const r = Object.assign({}, readNow); r[st.id] = st.score || 1e-9; readNow = r
                stories = stories.map(x => x.id === st.id ? Object.assign({}, x, { read: true }) : x)
                const next = ReadMarks.markRead(store.items, store.feeds, st.id)
                if (next) { store.items = next.items; store.feeds = next.feeds; newCount = ReadMarks.newCount(next.items) }
            }
            if (opened) store.opened(st.id)
            else if (!st.read) store.setRead(st.id, true)
        }
        function openBook(b) {
            if (!b || b.error) return
            lastPlace.drop()
            book = b
            if (b.format === "pdf") { pdfView.open(b); pdfView.forceActiveFocus() }
            else { bookView.open(b); bookView.forceActiveFocus() }
        }
        function closeAll() {
            if (reading) {
                reading = null
                if (sourceKind === "later") filter()    // what was read to its end leaves the list now
                front.forceActiveFocus()
            }
            if (book) { book = null; shelfView.forceActiveFocus() }
        }
        // A story by its id (Claude's reader_open), in its feed, or in Read later or Saved when its feed is gone. A window
        // just started has no stories yet, and one fetched since its last view isn't among them: it opens on the next view
        property string pendingStory: ""
        function openId(id, again) {
            const it = store.items.find(x => x.id === id)
            if (!it) { if (!again) { pendingStory = id; store.load() } else pendingStory = ""; return }
            pendingStory = ""
            let at = sourceOf(it.feed)
            if (at < 0) at = sourceOf(it.later ? "later" : "saved")
            pickSource(at)
            const i = stories.findIndex(x => x.id === id)
            if (i >= 0) open(i)
        }
        function openPending() { if (pendingStory) openId(pendingStory, true) }
        function turn(d) {
            if (reading) article.turn(d)
            else if (book && book.format === "pdf") pdfView.turn(d)
            else if (book) bookView.turn(d)
            else front.turn(d)
        }
        // [ ]: the story before or after in the source's order
        function openNext(d) { if (readingIndex + d >= 0 && readingIndex + d < stories.length) open(readingIndex + d) }
        // A story's mark (saved, later) on or off, shown at once while lib/reader.py writes it. Read later keeps when it
        // went in (its order there); off is 0, as `reader.py view` gives it
        function setMark(st, key, on) {
            const v = key === "later" ? (on ? Math.floor(Date.now() / 1000) : 0) : on
            const put = x => { const y = Object.assign({}, x); y[key] = v; return y }
            if (key === "later") store.setLater(st.id, on); else store.setSaved(st.id, on)
            store.items = store.items.map(x => x.id === st.id ? put(x) : x)
            stories = stories.map(x => x.id === st.id ? put(x) : x)
            if (key === "later") laterCount += on ? 1 : -1; else savedCount += on ? 1 : -1
            if (reading && reading.id === st.id) reading = put(reading)
            if (article.story.id === st.id) article.story = put(article.story)     // its toolbar's buttons
            if (front.preview.story.id === st.id) front.preview.story = put(front.preview.story)
        }
        function toggleSaved(st) {
            if (!st) return
            setMark(st, "saved", !st.saved)
            say(st.saved ? "No longer saved" : "Saved")
        }
        function toggleLater(st) {
            if (!st) return
            setMark(st, "later", !st.later)
            say(st.later ? "Out of Read later" : "In Read later")
        }
        // Read to its end (ArticleView): out of the queue. It stays in Read later's list until the article closes, so
        // [ ] still go through the list as it was
        function finishedLater(st) {
            if (!st || !st.later) return
            setMark(st, "later", false)
            say("Read: out of Read later")
        }
        // Right click on a story, on the cards or the list: Read later, Save, Copy Link (StoryMenu.qml); the rows' names
        function storyMenu(i, item, pos) { return stories[i] ? storyMenuItem.openFor(stories[i], item, pos) : "" }

        // The selection's area under the window's x, y (the article's, the list's pane's or the book's), f's answer
        function pointer(x, y, f) {
            const a = [article.selectArea, front.preview.selectArea, bookView.selectArea].find(s => s && s.visible)
            if (!a) return ""
            a.p = a.mapFromItem(null, x, y)
            return f(a) || ""
        }

        // A link in an article opens on the web: an article can come from anyone, and another scheme (file:, an app's
        // own) would open something on this computer at its word
        function openUrl(url) { if (/^https?:\/\//i.test(url)) Qt.openUrlExternally(url) }
        function addFeed() { if (!addPanel.visible) addPanel.open(true) }       // open, it may be looking for the feed typed
        function newFeed() { addPanel.open(false) }     // an empty field
        function openContents() { toc.open() }
        function openLink(st) {
            if (st && /^https?:\/\//.test(st.link)) Qt.openUrlExternally(st.link)
        }
        // Copy Link in a story's or an article's right-click menu (#5412): the story's own address on the web, as Open in
        // the browser would open it; a book's chapter has none, and its menu no such row (hasLink)
        function hasLink(st) { return !!st && /^https?:\/\//i.test(st.link || "") }
        function copyLink(st) { if (hasLink(st)) { clip.copy(st.link); say("Link copied") } }
        // r F2 or the feed's menu: its name in a prompt; empty gives back the feed's own, tidied (lib/feedname.py)
        function askRename(i) {
            const s = sources[i]
            if (!s || s.kind !== "feed") return
            namePrompt.ask("Rename the feed", s.name, t => {
                if (t === s.name) return
                store.rename(s.id, t)
                win.say(t ? "Renamed " + t : "The feed's own name again")
            }, -1, "Empty: the feed's own name.")
        }
        function feedMenu(i, item, pos) { feedMenuItem.openFor(i, item, pos) }
        function askRemove(i) {
            const s = sources[i]
            if (!s || s.kind !== "feed") return
            confirm.ask("Remove " + s.name + "?", "Its stories go too; the ones you saved stay in Saved.", "Remove",
                        () => { store.remove(s.id); win.say("Removed " + s.name) })
        }
        // d on the Feeds page: the marked feeds, or the picked one, after asking
        function askRemoveFeeds(ids) {
            if (ids.length === 1) { askRemove(sourceOf(ids[0])); return }
            // The names, so what goes can be checked: the first few, then how many more
            const names = ids.map(id => feedName(id))
            const listed = names.slice(0, 4).join(", ") + (names.length > 4 ? " and " + (names.length - 4) + " more" : "")
            confirm.ask("Remove " + ids.length + " feeds?", listed + ". Their stories go too; the ones you saved stay in Saved.", "Remove",
                        () => { for (const id of ids) store.remove(id); win.say("Removed " + ids.length + " feeds") })
        }

        property string note: ""
        function say(t) { note = t; noteTimer.restart() }
        Timer { id: noteTimer; interval: 3500; onTriggered: win.note = "" }

        Shortcut { sequences: ["Ctrl++", "Ctrl+=", "Meta++", "Meta+="]; onActivated: win.textSize(1) }
        Shortcut { sequences: ["Ctrl+-", "Meta+-"]; onActivated: win.textSize(-1) }
        // The text selected with the mouse (TextSelect.qml); Hyprland sends ⌘C as Ctrl+Insert (AppSelection.isCopy)
        Shortcut { sequences: ["Ctrl+C", "Meta+C", "Ctrl+Insert"]; enabled: AppSelection.text !== ""; onActivated: AppSelection.copy() }

        readonly property int sidebarMin: 900
        property var sidebarChoice: null
        readonly property bool sidebarShown: sidebarChoice !== null ? sidebarChoice : width >= sidebarMin

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }
            ReaderKeys {
                id: keys
                win: win; c: win.look; sheet: sheet; feedsPage: feedsView; goTo: sourceJump
                page: win.feedsPage ? feedsView : win.reading ? article : win.book ? (win.book.format === "pdf" ? pdfView : bookView)
                    : win.shelving ? shelfView : front.preview.focus ? front.preview : frontKeys
            }

            ReaderSidebar {
                id: sidebar
                // Lost to a panel (its behind turns content off), not to the page
                onFocusChanged: if (!focus) Qt.callLater(() => { if (!content.enabled) win.backToSide = true })
                Layout.preferredWidth: 212
                visible: win.sidebarShown
                c: win.look
                app: win
            }

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Front {
                    id: front
                    anchors.fill: parent
                    // Nor while the last place waits for the library: New's first story would be read meanwhile
                    visible: !win.shelving && !win.reading && !win.feedsPage && !lastPlace.kept
                    c: win.look; t: type; app: win
                    title: (win.sources[win.source] || {}).name || ""
                    subtitle: win.subtitle
                    stories: win.stories
                    listMode: win.settings.layout === "list"
                    onModePicked: list => win.setting("layout", list ? "list" : "front")
                    offerAdd: store.loaded && store.feeds.length === 0
                    onAddFeed: addPanel.open(true)
                    emptyTitle: !store.loaded ? "" : store.feeds.length === 0 ? "No feeds yet" : ""
                    empty: !store.loaded ? ""
                         : store.feeds.length === 0 ? "Paste a feed's address, or a site's: Reader finds its feed."
                         : win.sourceKind === "new" ? "Nothing new. The feeds are fetched every half hour."
                         : win.sourceKind === "saved" ? "Nothing saved yet: s saves a story."
                         : win.sourceKind === "later" ? "Nothing to read later: a puts a story here, and it leaves once read to its end."
                         : "No stories here yet."
                    onOpen: i => win.open(i)
                    onMenu: (i, item, pos) => win.storyMenu(i, item, pos)
                }
                ArticleView {
                    id: article
                    anchors.fill: parent
                    visible: !!win.reading
                    c: win.look; t: type; app: win
                    onBack: win.closeAll()
                }
                Library {
                    id: shelfView
                    anchors.fill: parent
                    visible: win.shelving && !win.book && !win.feedsPage
                    c: win.look; t: type; app: win
                    title: win.sourceKind === "magazines" ? "Magazines" : "Books"
                    kind: win.sourceKind === "magazines" ? "magazine" : "book"
                    books: win.shelf
                    dir: library.dir
                    loaded: library.loaded
                    onOpen: b => win.openBook(b)
                }
                BookView {
                    id: bookView
                    anchors.fill: parent
                    visible: !!win.book && win.book.format !== "pdf"
                    c: win.look; t: type; app: win; library: library
                    onBack: win.closeAll()
                }
                PdfView {
                    id: pdfView
                    anchors.fill: parent
                    visible: !!win.book && win.book.format === "pdf"
                    c: win.look; t: type; app: win; library: library
                    onBack: win.closeAll()
                }
                FeedsPage {
                    id: feedsView
                    anchors.fill: parent
                    visible: win.feedsPage
                    c: win.look; app: win
                }
            }
        }

        // The mouse's back and forward buttons: back as Esc, forward again to where it came from (#5461)
        MouseNav {
            enabled: content.enabled           // off while a panel or question is open over the window (behind: content)
            app: win; epub: bookView; pdf: pdfView; shelf: library
        }
        AddFeedPanel { id: addPanel; behind: content; c: win.look; app: win; onClosed: win.refocus() }
        SourceJump { id: sourceJump; c: win.look; app: win }
        StoryMenu { id: storyMenuItem; c: win.look; app: win }
        ClipCopy { id: clip }
        FeedMenu { id: feedMenuItem; c: win.look; app: win }
        AppPrompt { id: namePrompt; behind: content; c: win.look; okLabel: "Rename"; onClosed: win.refocus() }
        ConfirmPanel { id: confirm; behind: content; c: win.look; onClosed: win.refocus() }
        TocPanel {
            id: toc
            behind: content
            c: win.look
            titles: bookView.part.titles || []
            opens: bookView.part.opens || []
            current: bookView.part.n || 0
            onPicked: n => bookView.load(n, null)
            onClosed: bookView.forceActiveFocus()
        }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        // Over it all, so a drop anywhere adds; under the note, which tells how it went
        BookDrop {
            id: bookDrop
            anchors.fill: parent
            c: win.look; library: library; toast: toast
            onAdded: (id, kind) => {
                if (id) { win.closeAll(); win.openBook(library.book(id)) }
                else if (kind) win.pickSource(win.sourceOf(kind === "magazine" ? "magazines" : "books"))
            }
        }
        AppToast { id: toast; c: win.look }
    }
    ReaderPlace { id: lastPlace; win: win; front: front; article: article; feedsView: feedsView; shelf: shelfView; store: store; library: library }
    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
