import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Nightdrive Reader: feeds read like a magazine. The sidebar has New (the unread stories of the last days, the most
// important first: lib/rank.py), Saved and the feeds; a source opens as a front page turned a page at a time (Front.qml),
// and a story as an article in columns, also turned a page at a time (ArticleView.qml). lib/reader.py does the work.
ShellRoot {
    id: shell
    FloatingWindow {
        id: win
        title: "Reader"
        implicitWidth: 1280
        implicitHeight: 860
        color: c.bg
        onClosed: Qt.quit()

        AppLook { id: c }
        Type { id: type; scale: win.settings.scale || 1.0 }
        readonly property QtObject look: c
        readonly property alias store: store

        IpcHandler {
            target: "reader"
            function refresh(): void { store.load() }
            function fetch(): void { store.fetch() }
            function add(url: string): void { addPanel.open(false); addPanel.fill(url) }
            function openSettings(): void { feedsPanel.open() }
            function source(i: int): void { win.pickSource(i) }
            function openStory(i: int): void { win.open(i) }
            function turn(d: int): void { if (win.reading) article.turn(d); else front.turn(d) }
            function back(): void { win.closeArticle() }
        }

        // Settings: the text size; kept in ~/.config/reader/settings.json
        property var settings: ({ scale: 1.0 })
        FileView {
            id: settingsFile
            path: Quickshell.env("HOME") + "/.config/reader/settings.json"
            printErrors: false
            onLoaded: { try { win.settings = Object.assign({ scale: 1.0 }, JSON.parse(text())) } catch (e) {} }
        }
        function setting(key, value) {
            const s = Object.assign({}, settings); s[key] = value; settings = s
            settingsFile.setText(JSON.stringify(s, null, 2) + "\n")
        }
        function textSize(d) { if (d > 0) type.bigger(); else type.smaller(); setting("scale", type.scale) }

        Store {
            id: store
            onReloaded: win.filter()
            onAdded: feed => { win.wantFeed = feed.id }
        }
        property string wantFeed: ""        // a feed just added: its front page once the view has it
        // At start, what was fetched last shows at once and a fetch runs; then every FETCH_MINUTES while open
        readonly property int fetchMinutes: 30
        Component.onCompleted: { store.load(); store.fetch(); front.forceActiveFocus() }
        Timer { interval: win.fetchMinutes * 60000; running: true; repeat: true; onTriggered: store.fetch() }

        // The sidebar's rows: New, Saved, then the feeds
        readonly property var sources: {
            const rows = [{ kind: "new", key: "new", name: "New", glyph: "newspaper", count: newCount },
                          { kind: "saved", key: "saved", name: "Saved", glyph: "bookmark", count: savedCount }]
            for (const f of store.feeds)
                rows.push({ kind: "feed", key: f.id, id: f.id, name: f.title, glyph: f.error ? "circle-alert" : "rss",
                            count: f.error ? "!" : f.unread || "", error: f.error })
            return rows
        }
        property int newCount: 0
        property int savedCount: 0
        property int source: 0
        property var stories: []            // the source's, in the order its front page shows them
        property var readNow: ({})          // read in this session: they stay on New, dimmed, until the next fetch
        readonly property bool dimRead: (sources[source] || {}).kind !== "saved"

        function feedName(id) {
            const f = store.feeds.find(x => x.id === id)
            return f ? f.title : ""
        }
        // A story's time on its card: 40 min, 3 h, yesterday, 12 Dec
        function ago(t) {
            if (!t) return ""
            const s = Date.now() / 1000 - t
            if (s < 3600) return Math.max(1, Math.round(s / 60)) + " min"
            if (s < 86400) return Math.round(s / 3600) + " h"
            const d = new Date(t * 1000), y = new Date(); y.setDate(y.getDate() - 1)
            if (d.toDateString() === y.toDateString()) return "yesterday"
            return Qt.formatDate(d, d.getFullYear() === new Date().getFullYear() ? "d MMM" : "d MMM yyyy")
        }

        function filter() {
            const items = store.items
            newCount = items.filter(x => x.score > 0).length
            savedCount = items.filter(x => x.saved).length
            if (wantFeed) {
                const i = sources.findIndex(s => s.key === wantFeed)
                if (i >= 0) source = i
                wantFeed = ""
            }
            source = Math.min(source, sources.length - 1)
            const s = sources[source]
            let list
            if (s.kind === "new") list = items.filter(x => x.score > 0 || readNow[x.id]).sort((a, b) => b.score - a.score)
            else if (s.kind === "saved") list = items.filter(x => x.saved)
            else list = items.filter(x => x.feed === s.id)
            stories = list.map(x => readNow[x.id] ? Object.assign({}, x, { read: true }) : x)
        }
        function pickSource(i) {
            if (i < 0 || i >= sources.length) return
            closeArticle()
            source = i
            readNow = ({})
            filter()
            front.first()
            front.forceActiveFocus()
        }
        readonly property string subtitle: {
            const s = sources[source] || {}
            if (s.kind === "new") return Qt.formatDate(new Date(), "dddd d MMMM") + (stories.length ? "  ·  " + stories.length + " unread" : "")
            if (s.kind === "saved") return stories.length + " saved"
            if (s.error) return "Didn't load: " + s.error
            return stories.length + " stories" + (s.count ? "  ·  " + s.count + " unread" : "")
        }

        // Reading: the story open as an article over the front page
        property var reading: null
        property int readingIndex: -1
        function open(i) {
            const st = stories[i]
            if (!st) return
            reading = st
            readingIndex = i
            front.current = i
            if (!st.read) {
                const r = Object.assign({}, readNow); r[st.id] = true; readNow = r
                stories = stories.map(x => x.id === st.id ? Object.assign({}, x, { read: true }) : x)
            }
            store.opened(st.id)
            article.show(st)
            article.forceActiveFocus()
        }
        function closeArticle() {
            if (!reading) return
            reading = null
            front.forceActiveFocus()
        }
        // [ ]: the story before or after in the source's order
        function openNext(d) { if (readingIndex + d >= 0 && readingIndex + d < stories.length) open(readingIndex + d) }
        function toggleSaved(st) {
            if (!st) return
            const on = !st.saved
            store.setSaved(st.id, on)
            store.items = store.items.map(x => x.id === st.id ? Object.assign({}, x, { saved: on }) : x)
            stories = stories.map(x => x.id === st.id ? Object.assign({}, x, { saved: on }) : x)
            savedCount += on ? 1 : -1
            if (reading && reading.id === st.id) reading = Object.assign({}, reading, { saved: on })
            say(on ? "Saved" : "No longer saved")
        }
        // A link in an article opens on the web: an article can come from anyone, and another scheme (file:, an app's
        // own) would open something on this computer at its word
        function openUrl(url) { if (/^https?:\/\//i.test(url)) Qt.openUrlExternally(url) }
        function addFeed() { addPanel.open(true) }
        function toggleSheet() { sheet.shown = !sheet.shown }
        function openLink(st) {
            if (st && /^https?:\/\//.test(st.link)) Qt.openUrlExternally(st.link)
        }
        function askRemove(i) {
            const s = sources[i]
            if (!s || s.kind !== "feed") return
            confirm.ask("Remove " + s.name + "?", "Its stories go too; the ones you saved stay in Saved.", "Remove",
                        () => { store.remove(s.id); win.source = 0; win.say("Removed " + s.name) })
        }

        property string note: ""
        function say(t) { note = t; noteTimer.restart() }
        Timer { id: noteTimer; interval: 3500; onTriggered: win.note = "" }

        Shortcut { sequences: ["Ctrl+N", "Meta+N"]; onActivated: addPanel.open(false) }  // an empty field
        Shortcut { sequences: ["Ctrl+V", "Meta+V"]; enabled: !addPanel.visible; onActivated: addPanel.open(true) }
        Shortcut { sequences: ["Ctrl+R", "Meta+R"]; onActivated: store.fetch() }
        Shortcut { sequences: ["Ctrl+,", "Meta+,"]; onActivated: feedsPanel.visible ? feedsPanel.close() : feedsPanel.open() }
        Shortcut { sequences: ["Ctrl+B", "Meta+B"]; onActivated: win.sidebarChoice = !win.sidebarShown }
        Shortcut { sequences: ["Ctrl++", "Ctrl+=", "Meta++", "Meta+="]; onActivated: win.textSize(1) }
        Shortcut { sequences: ["Ctrl+-", "Meta+-"]; onActivated: win.textSize(-1) }
        Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }

        readonly property int sidebarMin: 900
        property var sidebarChoice: null
        readonly property bool sidebarShown: sidebarChoice !== null ? sidebarChoice : width >= sidebarMin

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }
            Keys.onPressed: e => sheet.pressed(e)

            AppSidebar {
                Layout.preferredWidth: 212
                visible: win.sidebarShown
                c: win.look
                title: "Reader"
                headerHeight: 74
                contentTop: 92
                bottomMargin: 18
                Repeater {
                    model: win.sources
                    delegate: AppNavRow {
                        required property var modelData
                        required property int index
                        Layout.topMargin: index === 2 ? 18 : 0      // the feeds apart from New and Saved
                        c: win.look
                        glyph: modelData.glyph
                        label: modelData.name
                        count: String(modelData.count || "")
                        countColor: modelData.error ? c.danger : c.faint
                        selected: index === win.source
                        onClicked: win.pickSource(index)
                    }
                }
                Item { Layout.fillHeight: true }
                // How the feeds are: fetching, when they were last fetched, or what went wrong
                Text {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 16
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    text: win.note !== "" ? win.note
                        : store.fetching ? "Fetching…"
                        : store.lastFetch ? "Fetched at " + Qt.formatTime(new Date(store.lastFetch), "hh:mm") : ""
                    color: c.faint; font.family: c.font; font.pixelSize: 11
                }
                RowLayout {
                    Layout.leftMargin: 22; Layout.topMargin: 6
                    spacing: 2
                    AppIconButton { c: win.look; glyph: "plus"; tip: "Add a feed"; keys: "⌘N  ⌘V"; tipSide: "above"; onClicked: addPanel.open(true) }
                    AppIconButton { c: win.look; glyph: "refresh-cw"; tip: "Fetch now"; keys: "⌘R"; tipSide: "above"; onClicked: store.fetch() }
                    AppIconButton { c: win.look; glyph: "settings-2"; tip: "Feeds"; keys: "⌘,"; tipSide: "above"; onClicked: feedsPanel.open() }
                }
            }

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Front {
                    id: front
                    anchors.fill: parent
                    visible: !win.reading
                    c: win.look; t: type; app: win
                    title: (win.sources[win.source] || {}).name || ""
                    subtitle: win.subtitle
                    stories: win.stories
                    empty: !store.loaded ? ""
                         : store.feeds.length === 0 ? "Paste a feed's address, or a site's, to begin.\n⌘V"
                         : (win.sources[win.source] || {}).kind === "new" ? "Nothing new. The feeds are fetched every half hour."
                         : (win.sources[win.source] || {}).kind === "saved" ? "Nothing saved yet: s saves a story." : "No stories here yet."
                    onOpen: i => win.open(i)
                    Keys.onPressed: e => win.frontKey(e)
                }
                ArticleView {
                    id: article
                    anchors.fill: parent
                    visible: !!win.reading
                    c: win.look; t: type; app: win
                    onBack: win.closeArticle()
                }
            }
        }

        function frontKey(e) {
            const k = e.key, ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier), shift = e.modifiers & Qt.ShiftModifier
            c.moved(e)
            if (sheet.shown && k !== Qt.Key_Question) sheet.shown = false
            const cur = stories[front.current]
            if (ctrl && k === Qt.Key_Down) pickSource(source + 1)
            else if (ctrl && k === Qt.Key_Up) pickSource(source - 1)
            else if (ctrl) return
            else if (k === Qt.Key_Right || k === Qt.Key_L || k === Qt.Key_PageDown || (k === Qt.Key_Space && !shift)) front.turn(1)
            else if (k === Qt.Key_Left || k === Qt.Key_H || k === Qt.Key_PageUp || (k === Qt.Key_Space && shift)) front.turn(-1)
            else if (k === Qt.Key_Down || k === Qt.Key_J || k === Qt.Key_Tab) front.step(1)
            else if (k === Qt.Key_Up || k === Qt.Key_K || k === Qt.Key_Backtab) front.step(-1)
            else if (k === Qt.Key_Home) front.first()
            else if (k === Qt.Key_Return || k === Qt.Key_Enter) open(front.current)
            else if (k === Qt.Key_S) toggleSaved(cur)
            else if (k === Qt.Key_O) openLink(cur)
            else if (k === Qt.Key_Delete || k === Qt.Key_Backspace) askRemove(source)
            else if (k >= Qt.Key_1 && k <= Qt.Key_9) pickSource(k - Qt.Key_1)
            else if (k === Qt.Key_Question) sheet.shown = !sheet.shown
            else return
            e.accepted = true
        }

        AddFeedPanel { id: addPanel; behind: content; c: win.look; app: win; onClosed: front.forceActiveFocus() }
        FeedsPanel { id: feedsPanel; behind: content; c: win.look; app: win; onClosed: front.forceActiveFocus() }
        ConfirmPanel { id: confirm; behind: content; c: win.look; onClosed: front.forceActiveFocus() }

        KeySheet {
            id: sheet
            c: win.look
            groups: [
                { title: "Front page", keys: [["← →  Space", "Turn the page"], ["↑ ↓  j k", "Previous, next story"], ["⏎", "Read it"], ["s", "Save, or no longer"], ["o", "Open in the browser"],
                                              ["Ctrl ↑ ↓  1–9", "A row of the sidebar"], ["Delete", "Remove the feed"]] },
                { title: "Article", keys: [["← →  Space", "Turn the page"], ["Home End", "First, last page"], ["[  ]", "Story before, after"], ["⌘+  ⌘−", "Text size"], ["s", "Save"], ["o", "Open in the browser"], ["Esc", "Back to the front page"]] },
                { title: "Window", keys: [["⌘N  ⌘V", "Add a feed (⌘V pastes its address)"], ["⌘R", "Fetch now"], ["⌘,", "Feeds"], ["⌘B", "Hide or show the sidebar"], ["?", "These keys"]] }
            ]
        }
    }
}
