import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "kit/SharedKeys.js" as Shared

// Deck's window: the shelf, Curated, genre radio, Spotify search and the queue, with the player along the bottom. The music plays in
// `deck serve` (or a Deck in a terminal), which this only talks to: `deck ctl` for commands, its state file for what plays,
// and Deck's own files for the shelf and Curated. Closing the window leaves the music playing.
// This file only puts the window together: what it knows and does is in the parts below (Player, Library, Navigation…),
// what it shows in ViewHeader, ViewList, PlayerBar and the panels, each a file of its own. Claude beside it (⌘J) is
// DeckClaude.qml's: the taste, Curated on request and the queue (#5215).
ShellRoot {
    id: shell
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Deck"
        implicitWidth: 1080
        implicitHeight: 700
        color: c.bg
        onClosed: Qt.quit()

        // The look, as Mail's: the apps' kit (kit/AppLook.qml)
        AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as Tasks' (#3977)

        readonly property string home: Quickshell.env("HOME")
        // DECK_BIN: a Deck build being tried, in a test window, while the installed one goes on playing
        readonly property string deckBin: Quickshell.env("DECK_BIN") || home + "/.local/bin/deck"
        readonly property string runtime: (Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/deck"
        readonly property int headerHeight: 62      // the view's title bar, a line under it whatever it holds; the sidebar's title beside it
        readonly property int listGap: 12           // from the line to the first row, and to the sidebar's first section
        readonly property int listTop: headerHeight + 1 + listGap

        // The window's parts, each in its own file; they reach each other through the window (win.player, win.nav…)
        readonly property Player player: Player { win: win }               // what plays, `deck ctl`
        readonly property Library lib: Library { win: win }                // the shelf, Curated, history, genres
        readonly property Covers covers: Covers { win: win }               // covers' addresses from Spotify
        readonly property CurateSetup setup: CurateSetup { win: win }      // Deck's config, its setup, a new Curated list
        readonly property Navigation nav: Navigation { win: win }          // the section and the views opened in it
        readonly property Commands deck: Commands { win: win }             // Deck's JSON commands and the search
        readonly property Rows page: Rows { win: win }                     // the rows and titles of the view on top
        readonly property Actions act: Actions { win: win }                // what the keys and clicks do, the note (toast)
        readonly property Item list: viewList
        readonly property Item searchField: viewHeader.searchField
        readonly property Item outputs: outputsPopup
        readonly property Item sheet: keySheet
        readonly property Item toast: appToast                               // what just happened (act.note)

        // `deck-window search QUERY` (the launcher's "Search Spotify" row)
        IpcHandler {
            target: "deck"
            function search(query: string): void {
                win.nav.pickSection("search")
                win.searchField.text = query
                win.deck.search()
            }
            function section(id: string): void { win.nav.pickSection(id) }
            // Claude beside the music, shown or hidden; ask: a line to it, as written in its field (#5215)
            function claude(shown: bool): void { win.showClaude(shown) }
            function ask(text: string): void { win.showClaude(true); claude.send(text) }
            // A genre's view (its Play button), by Deck's id
            function radio(id: string): void {
                const g = win.lib.genres.find(g => g.id === id)
                if (!g) return
                win.nav.pickSection("radio")
                win.nav.push({ kind: "station", genre: g })
            }
        }

        // ⌘F and / search, ⌘1–6 the sections (plain 1–6 too, in the list's keys: ViewList); Ctrl+Q closes the window (the music plays on). ⌘Q, Hyprland's, quits the player
        // too (plugins/deck/quit-commands)
        Shortcut { sequences: ["Ctrl+F", "/"]; onActivated: win.nav.pickSection("search") }
        Shortcut { sequence: "Ctrl+Q"; onActivated: unsent.quit() }     // what is written to Claude is kept first
        // ⌘J: Claude (DeckClaude.qml), every app's key: shows it, goes to it, and from there hides it
        Shortcut { sequences: ["Ctrl+J", "Meta+J"]; enabled: content.enabled; onActivated: claude.turn(win.claudeShown, on => win.showClaude(on)) }
        Shortcut { sequences: ["Ctrl+B", "Meta+B"]; onActivated: win.nav.toggleSidebar() }
        // Like: ⌘L or Ctrl+L, as plain l opens a row in every app's list (#4097)
        Shortcut { sequences: ["Ctrl+L", "Meta+L"]; onActivated: win.player.toggleLike() }
        Shortcut { sequences: ["Ctrl+1", "Meta+1"]; onActivated: win.nav.pickSection("shelf") }
        Shortcut { sequences: ["Ctrl+2", "Meta+2"]; onActivated: win.nav.pickSection("curated") }
        Shortcut { sequences: ["Ctrl+3", "Meta+3"]; onActivated: win.nav.pickSection("radio") }
        Shortcut { sequences: ["Ctrl+4", "Meta+4"]; onActivated: win.nav.pickSection("search") }
        Shortcut { sequences: ["Ctrl+5", "Meta+5"]; onActivated: win.nav.pickSection("queue") }
        Shortcut { sequences: ["Ctrl+6", "Meta+6"]; onActivated: win.nav.pickSection("history") }
        Shortcut { sequences: ["Ctrl+7", "Meta+7"]; enabled: win.lib.christmasSeason; onActivated: win.nav.pickSection("christmas") }
        // Ctrl+↑ ↓ the previous and next section, as Mail's folders
        Shortcut { sequence: "Ctrl+Up"; onActivated: win.nav.stepSection(-1) }
        Shortcut { sequence: "Ctrl+Down"; onActivated: win.nav.stepSection(1) }

        // Claude beside the music, as Calendar's: the sections make way for it below claudeSidebarMin (⌘B brings them
        // back), and in one pane it takes the whole window
        property bool claudeShown: false
        readonly property int claudeSidebarMin: 1180
        readonly property bool claudeHere: claude.can && !claudeShown
        readonly property bool claudeCan: claude.can
        readonly property bool claudeCovers: claudeShown && nav.onePane
        readonly property bool claudeAsks: claude.ask !== null
        readonly property bool sidebarRoom: !claudeShown || width >= claudeSidebarMin || nav.sidebarChoice === true
        function showClaude(on) {
            // Without a Claude (no Claude Code, no Tasks, or not asked yet) nothing would show: the sections stay, and why
            if (on && !claude.can) { claude.turn(false, shown => { if (shown) win.showClaude(true) }); return }
            claudeShown = on
            if (on) Qt.callLater(claude.focusForward); else list.forceActiveFocus()
        }

        ColumnLayout {
            id: content          // what a panel turns off while it shows (AppPanel.behind)
            anchors.fill: parent
            spacing: 0
            // ? and Ctrl+? show the keys, as in Mail (KeySheet.qml)
            Keys.onPressed: e => keySheet.pressed(e)
            AppPointer { c: win.look }      // the pointer hides the keys' frame

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0

                // Sections: the title level with the view's, the first section level with the first row. In one pane, the
                // whole width while they show.
                AppSidebar {
                    id: sidebar
                    visible: win.nav.sidebarShown && win.sidebarRoom && !win.claudeCovers
                    Layout.preferredWidth: win.nav.onePane ? -1 : 196
                    Layout.fillWidth: win.nav.onePane
                    c: win.look
                    title: "Deck"
                    headerHeight: win.headerHeight
                    // The logo as Tasks', Calendar's and Contacts' (#3977): 19 px, its top 2 px over the page's line
                    titleSize: 19
                    titleY: c.top - (c.compact ? 0 : 2) - 2
                    FontMetrics { id: name17; font.family: win.look.mono; font.pixelSize: 17; font.weight: Font.Bold }
                    contentTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)
                    Repeater {
                        model: win.nav.sections
                        delegate: AppNavRow {
                            required property var modelData
                            c: win.look
                            glyph: modelData.glyph
                            label: modelData.name
                            selected: (win.nav.sectionsOpen || win.nav.sectionsKeyed ? win.nav.sectionCursor : win.nav.section) === modelData.id
                            active: win.nav.sectionsOpen || win.nav.sectionsKeyed      // the kit's frame: the keys are here
                            count: modelData.id === "queue" && win.player.queue.length ? win.player.queue.length
                                 : modelData.id === "curated" && win.lib.curated.length ? win.lib.curated.length : ""
                            onClicked: win.nav.pickSection(modelData.id)
                        }
                    }
                    Item { Layout.fillHeight: true }
                }

                // The view. While the sections show in one pane it is there at no width: its list keeps the keyboard, so
                // the arrows move in the sections and Space and the rest go on working
                ColumnLayout {
                    visible: !win.claudeCovers
                    Layout.preferredWidth: win.nav.sectionsOpen ? 0 : -1
                    Layout.fillWidth: !win.nav.sectionsOpen
                    Layout.fillHeight: true
                    clip: true
                    spacing: 0

                    ViewHeader {
                        id: viewHeader
                        win: win
                        Layout.fillWidth: true
                        // Contacts' header (#3977): 36 high, level with the sidebar's logo, no line under it
                        Layout.topMargin: c.top - (c.compact ? 0 : 2) - 7
                        Layout.preferredHeight: 36
                    }
                    // Room under the header, so the first row's top is level with the sidebar's first section (Jari, #3977)
                    Item {
                        Layout.fillWidth: true
                        Layout.preferredHeight: Math.max(0, sidebar.contentTop - (viewHeader.y + viewHeader.height) - win.listGap)
                    }
                    ViewList {
                        id: viewList
                        win: win
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.leftMargin: c.pad        // the rows' words at Tasks' indent (#3977)
                        Layout.rightMargin: c.pad
                    }
                }

                // A card with room around it, as Calendar's; the whole window in one pane
                DeckClaude {
                    id: claude
                    visible: win.claudeShown && can
                    Layout.fillWidth: win.claudeCovers
                    Layout.preferredWidth: win.claudeCovers ? -1 : Math.round(Math.min(440, Math.max(320, win.width * 0.36)))
                    Layout.fillHeight: true
                    Layout.margins: 14
                    win: win
                    c: win.look
                    toast: appToast
                    onHide: win.showClaude(false)
                    onLeave: win.list.forceActiveFocus()
                    // Asked while it is hidden: said once, and the button says it until it is answered
                    onAskChanged: if (ask && !win.claudeShown) appToast.show("Claude asks you something", { action: "Answer", run: () => win.showClaude(true) })
                }
            }

            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: c.divider }
            PlayerBar {
                id: playerBar
                win: win
                Layout.fillWidth: true
                Layout.preferredHeight: 92
            }
        }

        readonly property QtObject look: c
        readonly property var keyHelp: [
            { title: "Browse", keys: [Shared.line("move", "Move"), Shared.line("ends"), Shared.like("open", "⏎", "Open, or play a song (in the Queue: from there)"), Shared.like("open", "l", "Open"), Shared.like("back", "h", "Back; at a section: the sections (j k there, l back)"), Shared.like("close", "Esc  ⌫", "Back; at a section, narrow: the sections"), Shared.line("views", "Shelf, Curated, Radio, Search, Queue, History"), ["⌘1 … ⌘6", "The same, from the search field too"], Shared.line("stepView", "Previous, next section"), Shared.line("panes", "To the sections, and back"), Shared.line("sidebar", "Show or hide the sections"), Shared.line("search", "Search Spotify"), ["n", "What plays: its album or radio"], ["r", "Pick for me: an album you haven't played lately"],
                                      ["f", "A favourite genre, or not"], Shared.line("delete", "Out of the queue; Not for me in Curated")] },
            { title: "Claude", keys: [Shared.line("claude", "Claude: your taste, a Curated list, more for the queue; again, hide it")] },
            { title: "Play", keys: [["Space", "Play, pause"], ["← →", "Previous, next track"], [", .", "Back, ahead 10 seconds"], ["p", "Play the album, song or radio"], ["e", "Queue the album or song"], ["a", "On the shelf, or off it"],
                                    ["⌘L  Ctrl L", "Like the playing track"], ["o", "Where the sound plays"], Shared.like("help", "?  Ctrl ?", "These keys"), Shared.line("quit", "Quit, the music too (⌘W: only the window)")] }
        ]
        KeySheet { id: keySheet; c: win.look; groups: win.keyHelp }

        SetupPanel {
            behind: content
            win: win
            visible: win.setup.setupOffer
        }

        CuratePanel {
            id: curatePanel
            behind: content
            visible: win.setup.curateAsk
            c: win.look
            onAnswered: yes => {
                if (yes) win.setup.curate()
                else win.setup.curateAsk = false
                win.list.forceActiveFocus()
            }
        }

        OutputsPopup {
            id: outputsPopup
            win: win
            speaker: playerBar.speaker
            anchors.fill: parent
        }
        AppToast { id: appToast; c: win.look }
        // The mouse's back button: the view before, as Esc (#4947); only within a section, where Esc's last step
        // (the sections, a search field's focus) isn't a view to go back from. Deck keeps no views ahead: no forward.
        AppMouseNav { enabled: content.enabled; onBack: if (win.nav.stack.length > 1) win.nav.back() }
    }
    // Where the window is over a reload on save (#4178)
    DeckKeep { win: win }
    // What is written to Claude and not sent, on disk until it is (#5048)
    AppDraft {
        id: unsent
        name: "deck-claude"
        value: claude.unsent
        put: saved => { claude.putBack(saved); return true }
        onFailed: why => appToast.show(why, { danger: true })
    }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
