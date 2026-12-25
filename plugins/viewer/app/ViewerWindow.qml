import QtQuick
import QtQuick.Layouts
import Quickshell
import qs
import qs.kit
import "Zoom.js" as Z

// One of Viewer's windows, a document's (shell.qml makes one for each file, #5452): its pages one under another
// (Pages.qml), the zoom fitting the window's width until one is picked, the keys every app shares. Reading only: no
// forms, no notes on the pages. #5445 has the plan.
// The sidebar has the pages small and the contents (Sidebar.qml); the text can be searched (Search.qml, FindBar.qml),
// selected with the mouse and copied, and links go to their page or open in the browser (PageSlot.qml, #5447).
// ⌘P prints through the kit's AppPrintPanel (Files' Print), ⌘S saves a copy (SaveCopy.qml), and each file opens where it
// was left (Places.qml, #5448).
FloatingWindow {
    id: win
    AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
    required property var app               // shell.qml: the windows, the places, quitting
    // Closed (⌘W, the title bar): its place is written, and the last window's ends the process (review)
    onClosed: app.closed(win)
    // The file's name, unique among Viewer's windows: app.sh raises a window by its title (bin/viewer)
    title: app.titleOf(win, doc.name)
    readonly property string path: doc.path
    readonly property bool idle: !doc.path || !!doc.problem      // nothing worth keeping: the next file may take it
    // The last window used is the one IPC and `viewer` (bringing it forward) mean
    readonly property bool active: content.Window.active
    onActiveChanged: if (active) app.current = win
    implicitWidth: 900
    implicitHeight: 1000
    color: c.bg

    AppLook { id: c }
    KeyHelp { id: keyHelp }
    readonly property QtObject look: c

    Document { id: doc }
    Search { id: finder; document: doc; onMoved: pages.reveal(currentResultLink.page, currentResultBoundingRect) }
    ClipCopy { id: clip }
    readonly property var places: app.places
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
    function quit() { app.quit() }

    // The sidebar, at the right (#5458), shows in a window wide enough for it, until ⌘B, ⇧F or its button at the
    // top right chooses: for this window, and kept (Places.qml) for the windows opened after it
    property var ownSidebar: null           // this window's choice: the last one kept as it opened, null for none
    Component.onCompleted: ownSidebar = places.sidebar
    readonly property var sidebarChoice: ownSidebar
    readonly property int sidebarMin: 760
    readonly property bool sidebarShown: sidebarChoice !== null ? sidebarChoice : width >= sidebarMin
    function setSidebar(on) { ownSidebar = on; places.setSidebar(on) }
    function toggleSidebar() { setSidebar(!sidebarShown) }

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
    // The place to go to once the document is read, after a restart, a crash or a reload: { page, y }. Held a moment
    // after that too: the window gets its size from the compositor then, and the pages theirs with it
    property var at: null
    property bool cameBack: false           // its file is from before that: gone meanwhile, the window needn't say so
    Timer { id: held; interval: 1500; onTriggered: win.at = null }
    function putBack() { if (at && doc.ready) pages.restore(at.page, at.y) }
    Connections {
        target: pages
        enabled: held.running
        function onWidthChanged() { Qt.callLater(win.putBack) }
        function onHeightChanged() { Qt.callLater(win.putBack) }
        function onMovementStarted() { win.at = null }      // the user's own scroll
    }
    Connections { target: doc; function onMissingChanged() { if (doc.missing && win.cameBack) Qt.callLater(app.gone, win) } }
    // Nothing open, as a window starts
    function clear() { cameBack = false; at = null; placing = false; doc.open("") }
    property var recalled: null             // where this file was left, the last time it was open

    // back: where the window was in it before a restart, a crash or a reload. Set before the file is read, which may be
    // at once
    function open(path, back) {
        // A prompt still up for the last file goes (as Esc): its answer would be tried on this one
        if (prompt.done) prompt.answer(false)
        gave = false
        placeLater.stop()
        keepPlace()
        placing = true
        at = back || null
        cameBack = !!back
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
            const p = win.at, r = win.recalled
            win.recalled = null
            Qt.callLater(() => {
                // Back from a restart, where the window was; else where the file was left, the last time
                if (p) { win.putBack(); held.restart() }
                else if (r && r.page < doc.sizes.length) pages.restore(r.page, r.y || 0)
                else pages.goTo(0)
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

    // Over a restart, a crash and a reload each window opens again on its file, page and zoom (shell.qml's AppPlace)
    readonly property var kept: ({ path: doc.path, page: at ? at.page : pages.page, y: at ? at.y : Math.round(pages.pageY), fit: pages.fit, own: pages.own, tab: side.tab,
                                   sidebar: ownSidebar })
    function resume(k) {
        if (k.sidebar === true || k.sidebar === false) ownSidebar = k.sidebar
        if (k.tab) side.tab = k.tab
        if (!k.path) return
        pages.fit = k.fit === "page" ? "page" : "width"
        open(k.path, { page: k.page || 0, y: k.y || 0 })
        pages.own = k.own > 0 ? Z.clamp(k.own) : 0
    }

    function zoomBy(how) {
        if (how === "in") pages.zoomIn()
        else if (how === "out") pages.zoomOut()
        else if (how === "width" || how === "page") pages.fitTo(how)
        else if (how === "fit") pages.fitTo(pages.fit)
        else if (how === "toggle") pages.fitTo(pages.fit === "width" ? "page" : "width")
        else if (Number(how) > 0) pages.zoomTo(Number(how) / 100)
    }

    // What ViewerIpc.qml's calls do in the window they mean (app.current)
    readonly property QtObject api: QtObject {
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
            if (how === "toggle") win.toggleSidebar(); else win.setSidebar(how === "on")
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
                                    asking: !!prompt.done, problem: doc.problem, title: win.title })
        }
    }

    // The app's own; the shared ones are in AppKeys below
    Shortcut { sequences: ["Ctrl+=", "Ctrl++", "Ctrl+Shift+=", "Meta+=", "Meta++"]; enabled: !prompt.done; onActivated: pages.zoomIn() }
    Shortcut { sequences: ["Ctrl+-", "Meta+-"]; enabled: !prompt.done; onActivated: pages.zoomOut() }
    Shortcut { sequences: ["Ctrl+0", "Meta+0"]; enabled: !prompt.done; onActivated: pages.fitTo(pages.fit) }
    Shortcut { sequences: ["Ctrl+L", "Meta+L"]; enabled: !prompt.done && pages.count > 0; onActivated: bar.startTyping() }
    Shortcut { sequences: ["Ctrl+P", "Meta+P"]; enabled: !prompt.done; onActivated: win.printDoc() }
    Shortcut { sequences: ["Ctrl+S", "Meta+S", "Ctrl+Shift+S", "Meta+Shift+S"]; enabled: !prompt.done; onActivated: win.saveCopy() }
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
                    readonly property real line: 60     // j k's step
                    // In here, not beside the bar: its fields keep their own keys. No sidebar given, as it is for the
                    // mouse, and no rows: a page scrolls
                    AppKeys {
                        id: keys
                        app: "viewer"
                        c: win.look
                        sheet: sheet; list: pageKeys
                        sheetTakes: false       // a page is read on with the sheet up: a key closes it and does its thing
                        marks: false
                        // Print's panel leaves the page's ⌘ keys on, a password asked only the sidebar's
                        overPanel: prompt.done ? ["sidebar"] : ["sidebar", "search", "select", "copy"]
                        does: ({
                            move: d => pages.scrollBy(d * pageKeys.line),
                            ends: last => pages.goTo(last ? pages.count - 1 : 0),
                            views: i => pageKeys.type(String(i + 1)),
                            search: t => { if (t || pages.count > 0) win.openSearch() },     // ⌘F needs a document
                            select: t => { if (t !== "⌘a" || pages.count < 1) return keys.pass; pages.selectPage(pages.page) },
                            copy: () => win.copySelection(),
                            close: () => {
                                if (pages.selPage >= 0) pages.clearSelection()
                                else if (win.searching) win.closeSearch()
                                else return keys.pass
                            },
                            sidebar: () => win.toggleSidebar(),
                            quit: () => win.quit()
                        })
                        own: ({
                            Space: () => pages.stepPage(1), "⇧Space": () => pages.stepPage(-1),
                            PgDn: () => pages.stepPage(1), PgUp: () => pages.stepPage(-1),
                            z: () => win.zoomBy("toggle"),
                            n: () => pageKeys.match(1), "⇧N": () => pageKeys.match(-1),
                            "⇧F": () => win.toggleSidebar(),
                            "0": () => pageKeys.type("0"),
                            // ⇧ held changes nothing of these
                            "⇧J": () => pages.scrollBy(pageKeys.line), "⇧K": () => pages.scrollBy(-pageKeys.line),
                            "⇧PgDn": () => pages.stepPage(1), "⇧PgUp": () => pages.stepPage(-1),
                            "⇧Home": () => pages.goTo(0), "⇧End": () => pages.goTo(pages.count - 1),
                            "⇧Z": () => win.zoomBy("toggle")
                        })
                        ownRepeats: ["n", "⇧N", "⇧J", "⇧K", "⇧PgDn", "⇧PgUp"]
                    }
                    // A digit starts a page number in the bar, whose field takes the rest and ⏎
                    function type(digit) { if (pages.count < 1) return keys.pass; bar.startTyping(digit) }
                    function match(d) { if (!finder.query) return keys.pass; finder.step(d) }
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
    // Shows and hides the sidebar, at the window's top right: in the sidebar's empty header, or at the
    // bar's end (which keeps room for it) while the sidebar is hidden
    AppHeaderButton {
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
