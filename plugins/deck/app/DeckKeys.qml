import QtQuick
import qs
import qs.kit

// What the window's keys do: the shared ones by the kit's AppKeys, a player's own beside them (their sheet: shell.qml's
// keyHelp). The view's list keeps the keyboard also while the sections have the keys (Navigation), so Space, ← → and the
// rest of the player's work wherever you are. Its own file as the one place the keys are read.
AppKeys {
    id: keys
    required property var win
    readonly property var nav: win.nav
    readonly property var player: win.player
    readonly property var row: win.list.row

    app: "deck"
    c: win.look
    sheet: win.sheet
    sheetTakes: false                   // the music's keys go on working with the sheet up
    list: win.list
    marks: false
    rows: win.page.rows; index: win.list.currentIndex
    // Not search: its field would take the keys from the panel, and Esc with them. In one pane the sidebar would too, as
    // the sections come with the focus on the view's list (#5712)
    overPanel: nav.onePane ? [] : ["sidebar"]

    // The sections never take the focus: these are the keys on them
    inSidebar: nav.sectionsOpen || nav.sectionsKeyed
    navCount: nav.sections.length
    navIndex: nav.sections.findIndex(s => s.id === nav.sectionCursor)
    onNavPicked: i => nav.sectionCursor = nav.sections[i].id

    // From a field (the search, Claude's) ↑ ↓ and Tab don't reach the list, nor does ⌘⌫ from Claude's question
    readonly property bool atList: win.list.activeFocus
    // ↑ from a search's first row goes back to its field
    function stepRow(d) {
        const i = c.stepFrom(win.list, win.list.currentIndex, d)
        if (i >= 0) nav.moveTo(i)
        else if (nav.view.kind === "search") win.searchField.forceActiveFocus()
    }

    // The same from the list and from the sections
    readonly property var both: ({
        panes: () => { if (atList) nav.tabSections() },
        views: i => { if (i < nav.sections.length) nav.pickSection(nav.sections[i].id) },
        stepView: d => nav.stepSection(d),
        search: () => nav.pickSection("search"),
        sidebar: () => nav.toggleSidebar(),
        claude: () => win.toggleClaude(),
        quit: () => win.quit()
    })
    does: Object.assign({
        move: d => { if (atList) stepRow(d) },
        ends: last => nav.moveTo(last ? win.list.count - 1 : 0),
        // l never starts a song, ⏎ does (Actions.open)
        open: (row, i, t) => t === "l" ? win.act.open(row) : win.act.activate(row),
        back: () => nav.stepOut(),
        close: () => nav.back(),
        "delete": () => { if (atList) win.act.remove(row) }
    }, both)
    navDoes: Object.assign({
        open: (i, t) => t === "l" ? nav.stepIn() : nav.pickSection(nav.sectionCursor),
        back: () => {},                 // already out: not a step back in the view out of sight
        close: () => nav.leaveSections()
    }, both)

    readonly property var playing: ({
        Space: () => player.togglePlay(),
        "←": () => player.ctl(["previous"]), "→": () => player.next(),
        ",": () => player.seek((player.position - 10000) / player.duration),
        ".": () => player.seek((player.position + 10000) / player.duration),
        o: () => win.outputs.visible = !win.outputs.visible,
        n: () => nav.openPlaying(),
        r: () => win.act.pick(nav.section === "curated" ? "curated" : nav.section === "shelf" ? "shelf" : "")
    })
    readonly property var rowKeys: ({
        p: () => win.act.play(row),
        e: () => win.act.enqueue(row),
        a: () => win.act.shelve(row),
        f: () => win.act.favorite(nav.view.kind === "station" ? win.act.genreRow(nav.view.genre) : row)
    })
    ownRepeats: [",", "."]
    own: Object.assign({ "⌫": () => nav.back() }, playing, rowKeys)
    // Beside the sections the view's row is in sight and p e a f act on it; in one pane it isn't, and they do nothing
    navOwn: Object.assign({ "⌫": () => nav.leaveSections() }, playing, nav.sectionsOpen ? {} : rowKeys)

    // ⌘1–7 the sections from a text field too (plain 1–7 outside one). Off with the content while a panel is open over it,
    // as the kit's ⌘ keys: the section's view would take the keys from the panel (#5712)
    component SectionKey: Shortcut {
        required property int n
        sequences: ["Ctrl+" + n, "Meta+" + n]
        enabled: keys.enabled && n <= keys.nav.sections.length
        onActivated: keys.nav.pickSection(keys.nav.sections[n - 1].id)
    }
    SectionKey { n: 1 }
    SectionKey { n: 2 }
    SectionKey { n: 3 }
    SectionKey { n: 4 }
    SectionKey { n: 5 }
    SectionKey { n: 6 }
    SectionKey { n: 7 }                 // Christmas, in its season
}
