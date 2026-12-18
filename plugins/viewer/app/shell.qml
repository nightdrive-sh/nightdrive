import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Zoom.js" as Z

// Viewer, Nightdrive's PDF viewer: what opens a PDF from Files, Mail or a link once it is the PDF app (Settings › Apps ›
// Default apps). One document at a time, its pages one under another (Pages.qml), the zoom fitting the window's width
// until one is picked, the keys every app shares. Reading only: no forms, no notes on the pages. #5445 has the plan.
// The sidebar has the pages small and the contents (Sidebar.qml); the text can be searched (Search.qml, FindBar.qml),
// selected with the mouse and copied, and links go to their page or open in the browser (PageSlot.qml, #5447).
// ⌘P prints through the kit's AppPrintPanel (Files' Print), ⌘S saves a copy (SaveCopy.qml), and each file opens where it
// was left (Places.qml, #5448).
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        onClosed: win.quit()    // the place in the open file is written before the process ends (review)
        title: "Viewer"
        implicitWidth: 900
        implicitHeight: 1000
        color: c.bg

        AppLook { id: c }
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c

        Document { id: doc }
        Search { id: finder; document: doc; onMoved: pages.reveal(currentResultLink.page, currentResultBoundingRect) }
        ClipCopy { id: clip }
        Places { id: places }
        SaveCopy { id: saver; onSaid: (t, danger) => toast.show(t, { danger: danger }) }

        // ⌘P: the open PDF to a printer, the panel Files' ⌘P has; ⌘S ⇧⌘S: a copy of it, where the file dialog says
        function printDoc() {
            if (!doc.ready || prompt.done || printPanel.visible) return
            printPanel.open([{ name: doc.name, path: doc.path, dir: false, pdf: true }])   // read as one, whatever its name
        }
        function saveCopy(given) {
            if (!doc.path || prompt.done || printPanel.visible) return
            saver.ask(doc.path, given)
        }

        // The place in the open file (Places.qml): kept a moment after it moves, and as another file opens or the
        // window goes. Not while a file is being opened and put back where it was
        property bool placing: false
        function keepPlace() {
            if (placing || !doc.ready || !doc.path) return
            places.remember(doc.path, { page: pages.page, y: Math.round(pages.pageY), fit: pages.fit,
                                        own: Math.round(pages.own * 1000) / 1000 })
        }
        Timer { id: placeLater; interval: 400; onTriggered: win.keepPlace() }
        Connections {
            target: pages
            function onPageChanged() { placeLater.restart() }
            function onPageYChanged() { placeLater.restart() }
            function onOwnChanged() { placeLater.restart() }
            function onFitChanged() { placeLater.restart() }
        }
        function quit() { keepPlace(); places.save(); Qt.quit() }

        // The sidebar, at the right (#5458), shows in a window wide enough for it, until ⌘B, ⇧F or its button at the
        // top right chooses: the choice is kept (Places.qml), for the next window too
        readonly property var sidebarChoice: places.sidebar
        readonly property int sidebarMin: 760
        readonly property bool sidebarShown: sidebarChoice !== null ? sidebarChoice : width >= sidebarMin
        function toggleSidebar() { places.setSidebar(!sidebarShown) }

        // The search: ⌘F or / opens it in the bar, Esc (or ×) closes it and its marks go
        property bool searching: false
        function openSearch() {
            searching = true
            bar.find.focusField()
            if (bar.find.text) finder.find(bar.find.text, pages.page)     // the words of the last search, again
        }
        function closeSearch() {
            searching = false
            finder.query = ""
            pageKeys.forceActiveFocus()
        }

        // ⌘C c, the menu's Copy: the selected text, its lines as the page has them
        function copySelection() {
            const t = pages.selText.replace(/\r\n?/g, "\n")
            if (!t) return ""
            clip.copy(t)
            toast.show("Copied")
            return t
        }
        // A link clicked or picked in the menu: one in the document goes to its page, a web or mail link to the default
        // browser or mail app; any other kind (a file, a script) isn't opened at a document's word
        property string lastOpened: ""          // for tests: the address handed to the browser
        property bool dryLinks: false           // tests: say what would open, open nothing
        function follow(l) {
            if (!l) return
            if (l.page >= 0) { pages.goToPoint(l.page, l.location ? l.location.y : 0); return }
            if (!/^(https?|mailto):/i.test(l.url)) { toast.show("Viewer doesn't open this kind of link: " + l.url, { danger: true }); return }
            lastOpened = l.url
            if (!dryLinks) Qt.openUrlExternally(l.url)
        }
        function menuAt(slot, x, y) {
            return pageMenu.openAt(slot, x + slot.paperX, y, slot.linkAt(x, y), pages.selText !== "")
        }
        // A page's point (in points) as the window's mouse would give it, for tests over IPC
        function slotAt(page, f) {
            pages.goTo(page - 1)
            const s = pages.itemAtIndex(page - 1)
            return s ? f(s) : null
        }
        // A page to go to once the document is read: after a reload, the one it was on
        property int resumePage: -1
        property var recalled: null             // where this file was left, the last time it was open

        function open(path) {
            // A prompt still up for the last file goes (as Esc): its answer would be tried on this one
            if (prompt.done) prompt.answer(false)
            gave = false
            placeLater.stop()
            keepPlace()
            placing = true
            resumePage = -1
            recalled = places.recall(path)
            pages.fit = recalled && recalled.fit === "page" ? "page" : recalled ? "width" : pages.fit
            pages.own = recalled && recalled.own > 0 ? Z.clamp(recalled.own) : 0
            // The last file's selection and search go with it: its page numbers mean nothing in this one (review)
            pages.clearSelection()
            finder.query = ""
            doc.open(path)
            pageKeys.forceActiveFocus()
        }
        Connections {
            target: doc
            function onSizesChanged() {
                if (!doc.sizes.length) return
                const p = win.resumePage, r = win.recalled
                win.resumePage = -1
                win.recalled = null
                Qt.callLater(() => {
                    // After a reload, the page it was on; else where the file was left, the last time
                    if (p < 0 && r && r.page < doc.sizes.length) pages.restore(r.page, r.y || 0)
                    else pages.goTo(Math.max(0, p))
                    win.placing = false
                    places.touch(doc.path)      // opened again: among the newest, moved or not (review)
                    // A search left open searches the new file, from its first page
                    if (win.searching && bar.find.text) finder.find(bar.find.text, pages.page)
                })
            }
        }

        // The password, asked while the file is locked; Esc leaves it locked, saying so
        property bool gave: false               // the prompt was answered, not cancelled
        function askPassword() {
            if (!doc.locked || doc.refused || prompt.done) return
            prompt.ask(doc.wrong ? "That wasn't the password of " + doc.name : doc.name + " is locked",
                       "", pw => { win.gave = true; if (pw) doc.unlock(pw); else doc.refused = true },
                       -1, "It opens with its password.")
        }
        Connections { target: doc; function onLockedChanged() { Qt.callLater(win.askPassword) } }

        function zoomBy(how) {
            if (how === "in") pages.zoomIn()
            else if (how === "out") pages.zoomOut()
            else if (how === "width" || how === "page") pages.fitTo(how)
            else if (how === "fit") pages.fitTo(pages.fit)
            else if (how === "toggle") pages.fitTo(pages.fit === "width" ? "page" : "width")
            else if (Number(how) > 0) pages.zoomTo(Number(how) / 100)
        }

        IpcHandler {
            target: "viewer"
            function open(path: string): void { win.open(path) }
            function goTo(page: int): void { pages.goTo(page - 1) }
            // in, out, width, page, fit (⌘0), toggle (z), or a percentage
            function zoom(how: string): void { win.zoomBy(how) }
            // The password prompt answered as typed and ⏎ ("" as Esc), for tests
            function password(pw: string): void {
                if (!prompt.done) return
                if (!pw) { prompt.answer(false); return }
                prompt.input.text = pw
                prompt.answer(true)
            }
            // Where it is, for tests and scripts: the page from 1, the zoom as a share, what went wrong
            // The search as typed in its field; find(1) and find(-1) as ⏎ and ⇧⏎
            function search(q: string): void { win.openSearch(); bar.find.text = q; finder.find(q, pages.page) }
            function find(d: int): void { finder.step(d) }
            function closeSearch(): void { win.closeSearch() }
            // A drag with the mouse on page (from 1) from x1, y1 to x2, y2, in its points; the text selected comes back
            function select(page: int, x1: real, y1: real, x2: real, y2: real): string {
                return win.slotAt(page, s => {
                    pages.selectFrom(page - 1, x1, y1)
                    pages.selectTo(s, x2 * s.ppt, y2 * s.ppt)
                    pages.dragging = null
                    return pages.selText
                }) || ""
            }
            function selectPage(): string { pages.selectPage(pages.page); return pages.selText }
            function copy(): string { return win.copySelection() }
            // A click on page at x, y (points): a link's page or address comes back in state (dry: none opens)
            function click(page: int, x: real, y: real, dry: bool): void {
                win.dryLinks = dry
                win.slotAt(page, s => { const l = s.linkAt(x * s.ppt, y * s.ppt); if (l) win.follow(l); else pages.clearSelection(); return 1 })
            }
            // A right click there: its menu opens, its rows' names come back ("" when none opened)
            function menu(page: int, x: real, y: real): string {
                return win.slotAt(page, s => win.menuAt(s, x * s.ppt, y * s.ppt)) || ""
            }
            function closeMenu(): void { pageMenu.close() }
            // ⌘P's panel; ⌘S with the file dialog's answer given (no dialog), "" for the dialog itself
            function printDoc(): void { win.printDoc() }
            function closePrint(): void { printPanel.close() }
            function saveAs(to: string): void { win.saveCopy(to) }
            // The sidebar: "on", "off" or "toggle" (⌘B); its list: "pages" or "contents"; an entry of the contents
            function sidebar(how: string): void {
                if (how === "toggle") win.toggleSidebar(); else places.setSidebar(how === "on")
            }
            function sidebarTab(tab: string): void { side.tab = tab }
            function contents(i: int): void { const o = doc.outline[i]; if (o) pages.goToPoint(o.page, o.y) }
            function thumb(page: int): void { pages.goToPoint(page - 1, 0) }
            function state(): string {
                return JSON.stringify({ sidebar: win.sidebarShown, tab: side.shown, sideX: Math.round(side.x), width: Math.round(content.width), pagesW: Math.round(pages.width), outline: doc.outline.map(o => [o.level, o.title, o.page + 1]),
                                        outlineAt: side.outlineAt, printing: printPanel.visible, printFiles: printPanel.rows.map(r => r.path),
                                        saved: saver.last, saveSaid: saver.told, pageY: Math.round(pages.pageY), own: Math.round(pages.own * 1000) / 1000, query: finder.query, matches: finder.found,
                                        match: finder.shown, matchPage: finder.shown ? finder.currentPage + 1 : 0,
                                        selected: pages.selText.replace(/\r\n?/g, "\n"), selPage: pages.selPage + 1,
                                        opened: win.lastOpened, top: Math.round(pages.contentY), searching: win.searching, path: doc.path, status: doc.status, pages: doc.pageCount, page: pages.page + 1,
                                        label: Z.label(pages.page, pages.count), zoom: Math.round(pages.zoom * 1000) / 1000,
                                        fit: pages.own > 0 ? "" : pages.fit, locked: doc.locked, wrong: doc.wrong,
                                        asking: !!prompt.done, problem: doc.problem })
            }
        }
        // `viewer quit` and `restart` (the kit's app.sh) ask this first; there is nothing to save
        IpcHandler { target: "leave"; function quit(): void { win.quit() } }

        Shortcut { sequences: ["Ctrl+=", "Ctrl++", "Ctrl+Shift+=", "Meta+=", "Meta++"]; enabled: !prompt.done; onActivated: pages.zoomIn() }
        Shortcut { sequences: ["Ctrl+-", "Meta+-"]; enabled: !prompt.done; onActivated: pages.zoomOut() }
        Shortcut { sequences: ["Ctrl+0", "Meta+0"]; enabled: !prompt.done; onActivated: pages.fitTo(pages.fit) }
        Shortcut { sequences: ["Ctrl+L", "Meta+L"]; enabled: !prompt.done && pages.count > 0; onActivated: bar.startTyping() }
        Shortcut { sequences: ["Ctrl+F", "Meta+F"]; enabled: !prompt.done && pages.count > 0; onActivated: win.openSearch() }
        Shortcut { sequences: ["Ctrl+B", "Meta+B"]; onActivated: win.toggleSidebar() }
        // A text field with the keys copies and selects its own text (it takes ⌘C ⌘A before a Shortcut)
        Shortcut { sequences: ["Ctrl+C", "Meta+C"]; enabled: !prompt.done; onActivated: win.copySelection() }
        Shortcut { sequences: ["Ctrl+A", "Meta+A"]; enabled: !prompt.done && pages.count > 0; onActivated: pages.selectPage(pages.page) }
        Shortcut { sequences: ["Ctrl+P", "Meta+P"]; enabled: !prompt.done; onActivated: win.printDoc() }
        Shortcut { sequences: ["Ctrl+S", "Meta+S", "Ctrl+Shift+S", "Meta+Shift+S"]; enabled: !prompt.done; onActivated: win.saveCopy() }
        Shortcut { sequences: ["Ctrl+Q", "Meta+Q"]; onActivated: win.quit() }
        Shortcut { sequences: ["Ctrl+?", "Ctrl+Shift+/"]; onActivated: sheet.shown = !sheet.shown }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0

                ViewerBar {
                    id: bar
                    Layout.fillWidth: true
                    c: win.look
                    doc: doc
                    page: pages.page
                    count: pages.count
                    zoom: pages.zoom
                    fit: pages.fit
                    fitting: pages.own === 0
                    search: finder
                    searching: win.searching
                    onGoTo: i => pages.goTo(i)
                    onZoomIn: pages.zoomIn()
                    onZoomOut: pages.zoomOut()
                    onFitTo: how => pages.fitTo(how)
                    onPrintDoc: win.printDoc()
                    onSaveCopy: win.saveCopy()
                    endRoom: win.sidebarShown ? 0 : sideButton.width + 6
                    onDone: pageKeys.forceActiveFocus()
                }
                Connections {
                    target: bar.find
                    function onEdited(t) { finder.find(t, pages.page) }
                    function onStep(d) { finder.step(d) }
                    function onClosed() { win.closeSearch() }
                }

                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    Pages {
                        id: pages
                        anchors.fill: parent
                        c: win.look
                        doc: doc
                        search: finder
                        visible: doc.ready
                        onLinkClicked: l => win.follow(l)
                        onMenuAsked: (s, x, y) => win.menuAt(s, x, y)
                        onPressed: pageKeys.forceActiveFocus()
                    }

                    // The keys on the pages (the field in the bar has them while a page number is typed)
                    Item {
                        id: pageKeys
                        focus: true
                        property double gAt: 0              // the first g of gg
                        readonly property real line: 60     // j k's step
                        Keys.onPressed: e => {
                            sheet.pressed(e)
                            if (e.accepted || prompt.done) return
                            const mods = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)
                            if (mods) return
                            const shift = (e.modifiers & Qt.ShiftModifier) !== 0
                            const k = e.key
                            let done = true
                            if (k === Qt.Key_J || k === Qt.Key_Down) pages.scrollBy(line)
                            else if (k === Qt.Key_K || k === Qt.Key_Up) pages.scrollBy(-line)
                            else if (k === Qt.Key_PageDown || (k === Qt.Key_Space && !shift)) pages.stepPage(1)
                            else if (k === Qt.Key_PageUp || (k === Qt.Key_Space && shift)) pages.stepPage(-1)
                            else if (k === Qt.Key_Home) pages.goTo(0)
                            else if (k === Qt.Key_End || (k === Qt.Key_G && shift)) pages.goTo(pages.count - 1)
                            else if (k === Qt.Key_G) {
                                if (Date.now() - gAt < 600) { pages.goTo(0); gAt = 0 } else gAt = Date.now()
                            }
                            else if (k === Qt.Key_Z) win.zoomBy("toggle")
                            else if (k === Qt.Key_Slash) win.openSearch()
                            else if (k === Qt.Key_N && finder.query) finder.step(shift ? -1 : 1)
                            else if (k === Qt.Key_F && shift) win.toggleSidebar()
                            else if (k === Qt.Key_C && !shift) win.copySelection()
                            else if (k === Qt.Key_Escape && pages.selPage >= 0) pages.clearSelection()
                            else if (k === Qt.Key_Escape && win.searching) win.closeSearch()
                            else if (k >= Qt.Key_0 && k <= Qt.Key_9 && pages.count > 0) bar.startTyping(e.text)
                            else done = false
                            if (done) { c.moved(e); e.accepted = true }
                        }
                        Component.onCompleted: forceActiveFocus()
                    }

                    // Nothing open, the file not read yet, or what went wrong
                    AppEmpty {
                        anchors.centerIn: parent
                        c: win.look
                        visible: !doc.ready
                        danger: !!doc.problem
                        title: doc.problem ? doc.problem.title : !doc.path ? "No PDF open" : doc.locked ? doc.name + " is locked" : ""
                        text: doc.problem ? doc.problem.text : !doc.path ? "Open one from Files or Mail, or with viewer FILE." : ""
                    }
                }
            }

            Sidebar {
                id: side
                Layout.preferredWidth: 236
                visible: win.sidebarShown
                atRight: true
                c: win.look
                doc: doc
                page: pages.page
                pageY: pages.pageY
                onGoTo: (i, y) => { pages.goToPoint(i, y); pageKeys.forceActiveFocus() }
            }
        }
        // Shows and hides the sidebar, at the window's top right: in the sidebar's header beside its title, or at the
        // bar's end (which keeps room for it) while the sidebar is hidden
        AppIconButton {
            id: sideButton
            anchors.right: content.right; anchors.rightMargin: 12
            y: (bar.height - height) / 2
            c: win.look
            glyph: win.sidebarShown ? "panel-right-close" : "panel-right-open"
            tip: win.sidebarShown ? "Hide the sidebar" : "Show the sidebar: the pages small, the contents"
            keys: "⌘B"
            tipAlign: "right"
            onClicked: { win.toggleSidebar(); pageKeys.forceActiveFocus() }
        }

        PageMenu {
            id: pageMenu
            c: win.look
            onCopy: win.copySelection()
            onFollow: l => win.follow(l)
            onCopyLink: url => { clip.copy(url); toast.show("Link copied") }
        }
        AppPrompt {
            id: prompt
            behind: content
            c: win.look
            okLabel: "Open"
            input.echoMode: TextInput.Password
            onClosed: {
                if (!win.gave && doc.locked) doc.refused = true
                win.gave = false
                pageKeys.forceActiveFocus()
            }
        }
        AppPrintPanel {
            id: printPanel
            c: win.look
            behind: content
            duplex: places.duplex
            onDuplexChosen: on => places.setDuplex(on)
            onSaid: (t, danger) => toast.show(t, { danger: danger })
            onEnded: pageKeys.forceActiveFocus()
        }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    // Over Quickshell's reload (an update, a change to the app) the same file stays open on the same page and zoom
    AppKeep {
        name: "viewer"
        state: ({ path: doc.path, page: pages.page, fit: pages.fit, own: pages.own, sidebar: win.sidebarChoice, tab: side.tab })
        onLoaded: kept => {
            if (!kept) return
            if (kept.sidebar === true || kept.sidebar === false) places.setSidebar(kept.sidebar)
            if (kept.tab) side.tab = kept.tab
            if (!kept.path) return
            pages.fit = kept.fit === "page" ? "page" : "width"
            win.open(kept.path)
            pages.own = kept.own > 0 ? Z.clamp(kept.own) : 0
            win.resumePage = kept.page || 0
        }
    }
    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
