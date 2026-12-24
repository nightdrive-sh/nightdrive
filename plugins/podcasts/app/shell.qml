import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Words.js" as Words

// Podcasts, Nightdrive's podcast player: New episodes, Up Next and Search in the sidebar with the podcasts under them
// (NavSidebar), the page beside it (EpisodeList, EpisodePage, SearchPage, ForYouPage), the player along its foot (PlayerBar) and over
// everything when it is opened (NowPlaying). What there is comes from the `podcasts` command (Store), the sound from
// Player, and what is done to an episode is in Acts. This file holds them together: which page shows (Places), the
// panels over it and the place kept over a reload. The keys are PodKeys'.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}
        title: "Podcasts"
        implicitWidth: 1200
        implicitHeight: 800
        color: c.bg
        onClosed: quit()

        AppLook { id: c; compact: win.width < 900 }
        readonly property QtObject look: c
        KeyHelp { id: keyHelp }
        NdSettings { id: settings; area: "podcasts" }
        Store { id: store_; others: suggest_.rows.map(p => p.newest.id); onFailed: why => toast_.show(why, { danger: true }) }
        Covers { id: covers_; command: store_.command }
        Player {
            id: player_
            store: store_
            onFailed: why => toast_.show("Can’t play it: " + why, { danger: true })
            onEnded: id => acts_.finish(id)
            onTakenOver: device => toast_.show(device ? "Goes on on " + device : "Stopped here: something else plays")
        }
        MediaKeys { player: player_; covers: covers_; skipBack: win.skipBack; skipOn: win.skipOn }
        Downloads { id: downloads_; store: store_; follows: win.keepsQueue; onTrouble: why => toast_.show("Not downloaded: " + why, { danger: true }) }
        Acts { id: acts_; store: store_; player: player_; downloads: downloads_; toast: toast_ }
        Suggest { id: suggest_; store: store_ }
        Places { id: places; store: store_; onMoved: win.arrived() }

        // What the parts share -------------------------------------------------------------------------------------------
        readonly property var store: store_
        readonly property var covers: covers_
        readonly property var player: player_
        readonly property var downloads: downloads_
        readonly property var acts: acts_
        readonly property var toast: toast_
        readonly property var menu: menu_
        readonly property var prefs: settings
        readonly property int skipBack: settings.values.back || 15
        readonly property int skipOn: settings.values.on || 30
        readonly property bool keepsQueue: settings.values.downloads === "queue"
        readonly property string view: places.view
        // The pages of podcasts found, by a field at their top: Search and For you
        readonly property var finder: view === "search" ? search_ : view === "foryou" ? forYou_ : null
        readonly property var playingRow: store_.now ? [store_.now] : []
        property bool nowOpen: false
        onNowOpenChanged: (nowOpen ? now_ : pane).forceActiveFocus()    // the pane is off under it

        // The page's rows and the picked one ------------------------------------------------------------------------------
        // An episode's page has the episode as its one row, so each key does there what it does in a list
        readonly property var page: store_.page && !finder ? store_.page : null
        readonly property var episode: {
            const e = places.episode
            if (!e) return null
            const same = x => x && x.id === e.id
            return (page ? page.items.find(same) : null) || store_.queue.find(same) || store_.fresh.find(same) || (same(store_.now) ? store_.now : e)
        }
        readonly property var podcast: page || places.podcast || {}
        readonly property var rows: {
            switch (view) {
            case "queue": return store_.queue
            case "podcast": return page ? page.items : []
            case "episode": return episode ? [episode] : []
            case "search": case "foryou": return finder.rows
            }
            let last = ""
            return store_.fresh.map(e => {
                const day = Words.day(e.published, Regional.now, Regional.format), head = day !== last ? day : ""
                last = day
                return head ? Object.assign({ head: head }, e) : e
            })
        }
        property int index: -1
        // The row that was picked, wherever it is now; gone (heard, taken away), the one in its place
        onRowsChanged: {
            const i = rows.findIndex(r => r.id === places.pick)
            if (view === "episode") pickRow(rows.length - 1)
            else if (i >= 0) index = i
            else if (places.pick && rows.length) pickRow(Math.min(Math.max(0, index), rows.length - 1))
            else index = -1
        }
        function pickRow(i) { index = i; if (rows[i]) places.pick = rows[i].id }
        function arrived() {
            keys.clearMarks()
            index = rows.findIndex(r => r.id === places.pick)
            if (view === "episode") { index = 0; page_.contentY = 0 }
            else if (!finder && index < 0) list_.positionViewAtBeginning()
            if (!finder || finder.field.text) pane.forceActiveFocus()
        }

        // Going about ----------------------------------------------------------------------------------------------------
        function showRow(i) {
            const r = nav.rows[i]
            if (!r) return
            nowOpen = false
            if (r.view === "search" && view !== "search") { search(); return }
            if (r.view === "foryou" && view !== "foryou") { forYou(); return }
            places.to(r.podcast ? { view: "podcast", podcast: r.podcast } : { view: r.view }, true)
        }
        function openRow(r) {
            nowOpen = false
            if (finder) openPodcast(r)
            else if (view !== "episode" || r.id !== episode.id) places.to({ view: "episode", episode: r })
        }
        function openPodcast(p) { nowOpen = false; places.to({ view: "podcast", podcast: p }); keys.toList() }
        function openPodcastOf(e) {
            const id = store_.podcastOf(e.id)
            openPodcast(store_.podcasts.find(p => p.id === id) || { id: id, title: e.podcast, image: e.image, feed: e.feed || "", subscribed: false })
        }
        // A feed's address given as it is
        function openFeed(address) { openPodcast({ id: "", title: address.replace(/^\w+:\/*/, ""), image: "", feed: address, subscribed: false }) }
        function back() { return places.back() }
        function search() { nowOpen = false; keys.navOpen = false; places.to({ view: "search" }, true); search_.field.forceActiveFocus() }
        function forYou() { nowOpen = false; keys.navOpen = false; places.to({ view: "foryou" }, true); if (!forYou_.rows.length) forYou_.field.forceActiveFocus() }
        function fetch() { store_.fetch() }
        function openSettings() { settingsPanel.open() }
        function showNow() { if (store_.now) nowOpen = !nowOpen }
        function quit() { player_.leave(); Qt.quit() }
        function moveRow(d) { if (view === "queue" && rows[index]) acts_.move(rows[index], index + 1 + d) }
        function unsubscribeRow(i) { const r = nav.rows[i]; if (r && r.podcast) acts_.subscribe(r.podcast) }
        function menuAtPicked() {
            if (nowOpen) { menu_.episode(store_.now, now_, Qt.point(now_.width - 40, 50)); return }
            if (finder || !rows[index]) return
            const at = view === "episode" ? page_ : list_.itemAtIndex(index)
            if (at) menu_.episode(rows[index], at, Qt.point(Math.max(0, at.width - 290), view === "episode" ? 60 : at.height - 8))
        }
        function scrollPage(d) { page_.contentY = Math.max(0, Math.min(Math.max(0, page_.contentHeight - page_.height), page_.contentY + d * 60)) }

        AppKeep {
            name: "podcasts"
            state: ({ here: places.here(), trail: places.trail, words: search_.field.text, suggested: { said: suggest_.said, rows: suggest_.rows, asked: suggest_.asked, trouble: suggest_.trouble }, now: win.nowOpen, playing: player_.playing, id: player_.id, at: player_.at })
            onLoaded: k => {
                if (!k || !k.here) return
                search_.field.text = k.words
                if (k.words) search_.look()
                suggest_.put(k.suggested)
                forYou_.field.text = suggest_.said
                places.trail = k.trail
                places.put(k.here)
                win.nowOpen = k.now
                // The sound went with the old window: on from where it was
                if (k.playing) store_.refresh(() => { if (store_.now && store_.now.id === k.id) { player_.seek(k.at); player_.play() } })
            }
        }
        IpcHandler {
            target: "podcasts"
            function openSettings(): void { settingsPanel.open() }
            function play(): void { if (!player_.playing) player_.play() }
            function pause(): void { player_.pause() }
            function toggle(): void { player_.toggle() }
            function skip(seconds: real): void { player_.skip(seconds) }
            function go(row: int): void { win.showRow(row) }
            function open(index: int): void { if (win.rows[index]) win.openRow(win.rows[index]) }
            function now(): void { win.showNow() }
            function subscribe(): void { if (win.view === "podcast") acts_.subscribe(win.podcast) }
            function find(words: string): void { win.search(); search_.field.text = words; search_.look() }
            function suggest(words: string): void { win.forYou(); forYou_.say(words) }
            // Claude's podcasts_play (bin/podcasts play-episode); feed: its podcast's, when that isn't subscribed to
            function playEpisode(id: string, feed: string): void {
                if (store_.now && store_.now.id === id) { if (!player_.playing) player_.play() }
                else acts_.play({ id: id, feed: feed })
            }
            function state(): string {
                return JSON.stringify({ view: win.view, podcast: win.view === "podcast" ? win.podcast.title || "" : "", episode: win.view === "episode" ? win.episode.id : "", index: win.index, count: win.rows.length,
                    ids: win.rows.map(r => r.id), marks: keys.markedCount, now: store_.now ? store_.now.id : "", nowOpen: win.nowOpen, playing: player_.playing, loading: player_.loading,
                    place: Math.round(player_.position * 10) / 10, duration: player_.duration, elsewhere: player_.elsewhere, back: win.skipBack, on: win.skipOn, downloads: Object.keys(store_.downloads),
                    coming: downloads_.coming, podcasts: store_.podcasts.length, subscribed: win.view === "podcast" && !!win.podcast.subscribed, fresh: store_.fresh.length, queue: store_.queue.map(e => e.id), toast: toast_.text, said: suggest_.said, asking: suggest_.asking, suggested: suggest_.trouble, ready: store_.ready, trouble: store_.trouble })
            }
        }

        // `podcasts quit` and `restart` (kit/app.sh stop) end the window here, so how far one is, is kept
        IpcHandler { target: "leave"; function quit(): void { win.quit() } }

        Item {
            id: content
            anchors.fill: parent
            AppPointer { c: win.look }
            PodKeys {
                id: keys
                win: win
                c: win.look
                sheet: sheet
                sidebar: nav
                list: pane
                view: win.finder ? win.finder.list : list_
                search: win.finder ? win.finder.field : null
                goTo: goTo
                rows: win.rows; index: win.index
                onPicked: i => win.pickRow(i)
                navCount: nav.rows.length; navIndex: nav.index
            }
            NavSidebar {
                id: nav
                visible: keys.navShown
                enabled: !win.nowOpen
                anchors { left: parent.left; top: parent.top; bottom: keys.onePane ? bar.top : parent.bottom }
                width: keys.onePane ? parent.width : win.look.compact ? 212 : 250
                z: 1
                c: win.look
                store: store_
                covers: covers_
                view: places.trail.length ? places.trail[0].view : win.view
                podcast: { const p = places.trail.length ? places.trail[0].podcast : places.podcast; return p ? p.id : "" }
                onPicked: i => { win.showRow(i); if (!win.finder) keys.toList() }
                onMenuAsked: (p, item, at) => menu_.podcast(p, item, at)
            }
            Item {
                id: pane
                readonly property real indent: width < 520 ? 16 : win.look.pad + 16
                visible: keys.listShown
                enabled: !win.nowOpen
                focus: true
                anchors { left: keys.navShown && !keys.onePane ? nav.right : parent.left; right: parent.right; top: parent.top; bottom: bar.top }
                PageTop {
                    id: top_
                    width: parent.width
                    z: 1
                    c: win.look; win: win
                    places: places
                    indent: pane.indent
                    sidebarShown: keys.navShown
                    onSidebarAsked: keys.toSidebar()
                }
                EpisodeList {
                    id: list_
                    visible: !win.finder && win.view !== "episode"
                    anchors { left: parent.left; right: parent.right; top: top_.bottom; bottom: parent.bottom }
                    anchors.leftMargin: pane.indent - win.look.rowPad; anchors.rightMargin: pane.indent - win.look.rowPad
                    anchors.topMargin: win.view === "podcast" ? 0 : 10
                    c: win.look; win: win
                    keys: keys
                    active: pane.activeFocus
                    rows: visible ? win.rows : []
                    index: win.index
                    covers: win.view !== "podcast"
                    grips: win.view === "queue"
                    onPicked: i => win.pickRow(i)
                    onMenuAsked: (e, item, at) => menu_.episode(e, item, at)
                    header: win.view === "podcast" ? head : null
                    Component {
                        // By the list: `win: win` in a component of its own would be the head's own property
                        id: head
                        PodcastHead { width: ListView.view.width; indent: list_.c.rowPad; c: list_.c; win: list_.win; podcast: list_.win.podcast; failed: places.failed }
                    }
                }
                EpisodePage {
                    id: page_
                    visible: win.view === "episode"
                    anchors { left: parent.left; right: parent.right; top: top_.bottom; bottom: parent.bottom }
                    c: win.look; win: win
                    indent: pane.indent
                    episode: win.episode || ({ id: "", title: "", podcast: "", about: "", image: "", place: 0, secs: 0 })
                }
                SearchPage {
                    id: search_
                    visible: win.view === "search"
                    anchors { left: parent.left; right: parent.right; top: top_.bottom; bottom: parent.bottom; topMargin: 16 }
                    c: win.look; win: win
                    indent: pane.indent
                    index: win.index
                    active: pane.activeFocus
                    onPicked: i => win.pickRow(i)
                }
                ForYouPage {
                    id: forYou_
                    visible: win.view === "foryou"
                    anchors { left: parent.left; right: parent.right; top: top_.bottom; bottom: parent.bottom; topMargin: 16 }
                    c: win.look; win: win
                    from: suggest_
                    indent: pane.indent
                    index: win.index
                    active: pane.activeFocus
                    onPicked: i => win.pickRow(i)
                }
                AppEmpty {
                    anchors.centerIn: parent
                    c: win.look
                    visible: store_.ready && !win.rows.length && (win.view === "new" || win.view === "queue")
                    title: win.view === "queue" ? "Nothing in Up Next" : store_.podcasts.length ? "You have heard what is new" : "No podcasts yet"
                    text: win.view === "queue" ? "q on an episode puts it here, and they play one after another"
                        : store_.podcasts.length ? "New episodes come here as they are out" : "Search finds one by its name, or takes a feed’s address"
                }
                AppButton {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: parent.height / 2 + 46
                    visible: store_.ready && win.view === "new" && !store_.podcasts.length
                    c: win.look; large: true; strong: true
                    glyph: "search"; label: "Search"; tip: "Find podcasts"; keys: "/"
                    onClicked: win.search()
                }
            }
            PlayerBar {
                id: bar
                enabled: !win.nowOpen
                anchors { left: keys.navShown && !keys.onePane ? nav.right : parent.left; right: parent.right; bottom: parent.bottom }
                z: 1
                c: win.look; win: win
            }
            NowPlaying { id: now_; z: 2; c: win.look; win: win; open: win.nowOpen }
            AppMouseNav { onBack: { if (win.nowOpen) win.nowOpen = false; else win.back() } }
        }

        PodMenu { id: menu_; c: win.look; win: win }
        AppGoTo {
            id: goTo
            c: win.look
            placeholder: "Go to a podcast"
            places: () => nav.rows.map((r, i) => ({ text: r.podcast ? r.podcast.title : r.label, glyph: r.glyph || "podcast", row: i }))
            onPicked: r => { win.showRow(r.row); if (!win.finder) keys.toList() }
        }
        SettingsPanel { id: settingsPanel; behind: content; c: win.look; win: win; onClosed: pane.forceActiveFocus() }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast_; c: win.look }
    }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
