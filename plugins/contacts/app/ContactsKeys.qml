import QtQuick
import qs.kit

// Contacts' keys: the shared ones from the kit's AppKeys (#5695), here only what they do. Three places have them: the
// sidebar's accounts and groups, the list, and the card. Tab goes between the sidebar and the other two, as in every app
// (#5667); ⏎ l o → go on from the list to the card, and Esc h ← back. On the card they are on a line of it at a time
// (ContactCard's line), so a number or an address can be copied without the mouse; in a narrow window, where the card is
// alone, Tab goes into its lines, and off them ↑ ↓ scroll and j k go to the next contact. The editor and the panels have
// their own.
AppKeys {
    id: root
    required property var win
    required property ContactCard card
    required property Item field            // the search's

    // The list keeps the focus for the sidebar too: which of the two the keys act on. The sidebar hides in a narrow
    // window, and they go back to the list with it
    property string pane: "list"
    readonly property string at: pane === "sources" && win.sidebarShown ? "sources" : "list"
    // Where the focus is: "" in the search's field, the editor and nowhere, whose keys aren't the list's
    readonly property string here: list.activeFocus ? "list" : card.activeFocus ? "card" : ""
    readonly property bool onLine: card.line >= 0 && card.line < card.lines.length

    function toRows() { pane = "list"; list.forceActiveFocus() }
    function toSources() { if (win.sidebarShown) { pane = "sources"; list.forceActiveFocus() } else toRows() }
    function toCard() {
        if (!win.contact) return
        if (win.onePane) win.openCard()
        else { card.forceActiveFocus(); card.line = 0 }
    }
    // Off the card: a line's Esc in a narrow window only lets go of the line
    function leaveCard(esc) {
        if (esc && onLine && win.onePane) card.line = -1
        else if (onLine && !win.onePane) toRows()
        else win.closeCard()
    }
    // A key's own meaning only off the lines: on one it is the list's
    function off(f) { return onLine ? pass : f() }
    // ⌘⌫ is a Shortcut, as ⌘C, which leaves the key sheet up: it would cover the question, whose ⏎ deletes
    function remove() { win.cheats = false; win.askDelete() }
    function page(up) { win.scrollCard((up ? -1 : 1) * (card.height - 80)) }

    app: "contacts"
    marks: false
    sheetTakes: false                       // with the sheet up a key does its own thing too
    // Whatever panel is up: Settings goes with its own key, and a new contact comes in its place
    overPanel: ["new", "reload", "settings", "sidebar"]
    inSidebar: here === "list" && at === "sources"
    navCount: here ? win.sources.length : 0
    navIndex: win.source
    onNavPicked: i => win.pickSource(i, true)
    count: here === "list" ? win.shown.length : 0
    index: win.current
    onPicked: i => win.pick(i)

    readonly property var both: ({
        "new": () => win.newContact(),
        search: () => field.forceActiveFocus(),
        sidebar: () => win.sidebarChoice = !win.sidebarShown,
        reload: () => win.load(),
        settings: () => win.showSettings = !win.showSettings,
        quit: () => win.quit()
    })
    // The list shows from its start, and has the keys; the one picked already too
    readonly property var sources: ({ views: i => win.pickSource(i), stepView: d => win.pickSource(win.source + d) })
    readonly property var listDoes: Object.assign({
        open: () => toCard(),
        back: () => toSources(), panes: () => toSources(),
        close: () => { if (!field.text) return pass; field.text = ""; win.filter(win.contact ? win.contact.id : "") },
        "delete": () => remove()
    }, sources)
    readonly property var cardDoes: Object.assign({}, sources, {
        move: d => { if (onLine) card.line = Math.max(0, Math.min(card.lines.length - 1, card.line + d)); else win.move(d) },
        // ⇧↑ ⇧↓ as without ⇧: nothing is marked
        select: t => t.startsWith("⇧") ? off(() => scroll(t === "⇧↑")) : pass,
        views: () => {},                    // a digit is no key of a card's
        open: (row, i, t) => { if (onLine && t !== "→") card.first(card.line) },
        copy: () => { win.cheats = false; if (onLine) card.act(card.line, "copy") },
        back: () => leaveCard(false), close: () => leaveCard(true),
        panes: t => { if (!win.onePane) toSources(); else card.line = t === "Tab" && !onLine && card.lines.length ? 0 : -1 },
        "delete": () => remove()
    })
    does: Object.assign({}, both, here === "list" ? listDoes : here === "card" ? cardDoes : {})
    navDoes: Object.assign({ open: () => toRows(), back: () => toRows(), panes: () => toRows(), close: () => toRows() }, both)

    function scroll(up) { win.scrollCard(up ? -win.arrowStep : win.arrowStep) }
    readonly property var scrolling: ({ Space: () => page(false), "⇧Space": () => page(true) })
    readonly property var contactKeys: ({ e: () => win.edit(), w: () => win.write() })
    readonly property var listOwn: Object.assign({ PgDn: () => win.move(10), PgUp: () => win.move(-10) }, scrolling)
    own: here === "list" ? Object.assign({ "⌫": () => remove() }, contactKeys, listOwn)
       : here === "card" ? Object.assign({
            "↑": () => off(() => scroll(true)), "↓": () => off(() => scroll(false)),
            PgDn: () => page(false), PgUp: () => page(true), "⌫": () => win.closeCard()
         }, contactKeys, scrolling)
       : ({})
    // Beside the sidebar the list and the card still scroll; what acts on the contact doesn't
    navOwn: listOwn

    // From a text too, so not one of own, which are the list's and the card's
    Shortcut { sequences: ["Ctrl+E", "Meta+E"]; onActivated: root.win.edit() }
}
