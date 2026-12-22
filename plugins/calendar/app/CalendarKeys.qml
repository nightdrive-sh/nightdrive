import QtQuick
import qs.kit

// Calendar's keys: the shared ones from the kit's AppKeys (#5696), here only what they do. Three places have them: the
// sidebar's calendars, the days (the month's grid, the hours), and a list of events (the agenda, a search's results). An
// event's card, its form and the other panels have their own. In the middle column, so what Claude's side leaves alone
// doesn't come here.
AppKeys {
    id: root
    required property var win
    required property var agenda            // AgendaList
    required property var searchView        // SearchView

    // The list of events the keys are in, or null: in the days, in the search's words, or beside in Claude (⌘⌫ comes from anywhere)
    readonly property var events: win.searching ? (searchView.list.activeFocus ? searchView.list : null)
                                : win.view === "agenda" && list.activeFocus ? agenda : null

    app: "calendar"
    marks: false
    // With the sheet up a key does its own thing too, but over a search Esc mustn't also leave it
    sheetTakes: win.searching
    // ⌘ + an arrow is the desktop's: only Ctrl ↑ ↓ step the calendars. A search has its results' keys alone: a day's, a
    // view's or a calendar's would change what is behind it
    takes: (t, e) => win.searching ? /^([jkgod\/]|⇧g|[⌘⇧]?[↑↓]|Home|End|PgUp|PgDn|⏎|Esc|Del|⌘?⌫)$/.test(t)
                                   : !(e.modifiers & Qt.MetaModifier && /[↑↓←→]$/.test(t))
    overPanel: ["reload", "sidebar", "settings", "undo"]
    inFields: ["undo"]
    inSidebar: win.inSidebar
    navCount: win.sources.length; navIndex: win.source
    onNavPicked: i => win.pickSource(i)

    function toView() { win.pane = "view" }
    // ⌘⌫ is a Shortcut, which leaves the key sheet up: it would cover the question, whose ⏎ deletes
    function remove() { win.cheats = false; if (events && events.currentEvent) win.deleteEvent(events.currentEvent) }
    function page(n) { if (win.searching) { if (events) events.move(10 * n) } else win.page(n) }

    readonly property var both: ({
        "new": () => { if (!win.claudeCovers) win.newEvent(win.day) },
        search: () => { if (!win.claudeCovers) win.openSearch("") },
        // Only while its toast shows: a ⌘Z later, meant for something else, mustn't take Claude's changes away
        undo: () => win.undo(),
        claude: () => win.turnClaude(),
        sidebar: () => win.sidebarChoice = !win.sidebarShown,
        reload: () => win.sync(),
        settings: () => win.turnSettings(),
        quit: () => win.quit()
    })
    does: Object.assign({
        move: d => { if (events) events.move(d); else if (!win.searching) win.moveDay(7 * d) },
        ends: last => { if (events) events.move(last ? events.eventCount : -events.eventCount) },
        open: () => { if (!events) win.openFirst(); else if (events.currentEvent) win.openEvent(events.currentEvent) },
        panes: () => { if (win.sidebarShown && !win.searching) win.pane = "sidebar" },     // hidden, there is nowhere to go
        // Among a search's results as without Ctrl
        stepView: d => { if (!win.searching) return pass; if (events) events.move(d) },
        close: () => { if (!win.searching) return pass; win.closeSearch() },
        "delete": () => remove()
    }, both)
    navDoes: Object.assign({ open: () => toView(), back: () => toView(), panes: () => toView(), close: () => toView() }, both)

    // The views on ⇧: d deletes and the other letters stay free, as in Nightdrive's other apps (#4097)
    navOwn: ({
        PgUp: () => page(-1), PgDn: () => page(1), "[": () => page(-1), "]": () => page(1),
        t: () => win.goToday(),
        "⇧M": () => win.view = "month", "⇧W": () => win.view = "week", "⇧D": () => win.view = "day", "⇧A": () => win.view = "agenda",
        "⇧C": () => win.pickColor(null)
    })
    // The days go in two directions, and the agenda's days as the grid's
    own: Object.assign({
        "←": () => win.moveDay(-1), h: () => win.moveDay(-1), "→": () => win.moveDay(1), l: () => win.moveDay(1),
        "⌫": () => remove()
    }, navOwn)
    ownRepeats: ["h", "l", "[", "]"]
}
