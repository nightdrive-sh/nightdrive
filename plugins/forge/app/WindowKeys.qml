import QtQuick
import qs.kit

// The window's keys (their sheet: KeyHelp.qml). The shared ones are the kit's AppKeys; here is only what they do in each
// place, and Forge's own: p prints, a print's page, a template's page, the print under way. The panels and the model full
// screen (Preview) have the keyboard themselves while they show.
AppKeys {
    id: keys
    required property var win
    required property var store
    required property var draft
    required property var actions
    required property var toast
    required property var printMarks        // LibraryMarks
    required property var library           // LibraryView
    required property var history           // HistoryView
    required property var page              // ModelPage
    required property var templates         // TemplatesView
    required property var templatePage      // TemplatePage
    required property var designs           // Designs
    required property var groups            // GroupActions

    // The place beside the sidebar: library, page (a print's), templates, template (one's page), history, printing
    readonly property string at: win.view === "library" && win.pageOpen ? "page"
                               : win.view === "templates" && win.templateOpen ? "template" : win.view
    readonly property bool inLibrary: at === "library" && !inSidebar
    // The print the letters are about: the page's, or the library's picked one (a group's row too)
    function subject() { return at === "page" ? store.find(draft.printId) : at === "library" ? store.current : null }

    app: "forge"
    sheetTakes: false                       // the key that closes the sheet does its own thing too
    // The sidebar never takes the focus: the window says when the keys are there
    inSidebar: win.inSidebar
    navCount: win.views.length
    navIndex: win.views.findIndex(v => v.id === win.view)
    onNavPicked: i => win.view = win.views[i].id

    // The list of the place; a page and the print under way have none
    readonly property var listed: at === "library" ? library : at === "templates" ? templates : at === "history" ? history : null
    view: listed ? listed.list : null
    rows: at === "library" ? store.shown : listed ? listed.rows : []
    index: at === "library" ? store.index : listed ? listed.index : -1
    onPicked: i => (at === "library" ? store : listed).pickAt(i)
    marks: inLibrary
    marking: ({
        count: printMarks.count,
        rows: () => printMarks.prints,
        toggle: i => printMarks.toggleAt(i),
        set: (i, on) => printMarks.set(store.shown[i], on),
        all: () => printMarks.all(),
        clear: () => printMarks.clear()
    })

    // These are about the row picked, so only where the keys are: never from a menu, or the model full screen over it
    asKeys: ["select", "delete", "cut", "copy", "paste"]
    overPanel: ["new", "search", "claude", "sidebar", "settings", "undo"]
    // An arrow comes from a field only where its cursor can't go: ↓ in Claude's empty one goes on to the next print
    inFields: ["undo", "F2", "⌘G", "⌘⇧G", "Menu", "⇧F10", "↑", "↓", "←", "→", "⇧↑", "⇧↓", "Home", "End",
               "Tab", "⇧Tab", "Ctrl ↑", "Ctrl ↓"]
    readonly property var both: ({
        views: i => { if (win.views[i]) win.show(win.views[i].id) },
        stepView: d => stepView(d),
        "new": () => win.makeNew(),
        undo: () => toast.act(),
        search: () => win.toSearch(),
        claude: () => win.turnClaude(),
        sidebar: () => win.toggleSidebar(),
        settings: () => win.openSettings(),
        quit: () => win.quit()
    })
    does: Object.assign({
        move: d => {
            if (at === "page") draft.stepMaterial(d)
            else if (at === "template") templatePage.focusFirst()
            else return pass
        },
        open: () => {
            const p = subject()
            if (at === "templates") templates.openPicked()
            else if (at === "history") win.openFromHistory(history.current)
            else if (at !== "library" || !p) return
            else if (p.kind === "group") store.openGroup(p.name)
            else win.openPrint(p.id)
        },
        back: () => goBack(),
        panes: () => win.toSidebar(),
        close: () => {
            if (at === "templates") win.show("library")
            // Settings open with the keys out of them (Claude and back): Esc closes it first
            else if (at === "template" && templatePage.settingsOpen) templatePage.closeSettings()
            else if (at !== "library") goBack()
            else if (printMarks.count) return pass      // the kit lets them go
            else if (groups.uncut()) return
            else if (store.query) store.search("")
            else if (store.group) store.closeGroup()
        },
        // A group's row (#5455): r renames the group; what is done to its prints is done in its list
        rename: () => {
            const p = subject()
            if (at === "templates") designs.rename(templates.picked)
            else if (p && p.kind === "group") groups.rename(p.name)
            else actions.rename(p)
        },
        "delete": (rows, key) => {
            const p = subject()
            if (at === "templates") designs.trash(templates.picked)
            else if (inLibrary && printMarks.count) actions.trashAll(printMarks.prints)
            else if (p && p.kind === "group") { if (key !== "⌘⌫") sayGroup(p) }
            else actions.trash(p)
        },
        // x cuts the marked ones or the picked one, v moves them where the list is (#5531; GroupActions)
        cut: rows => inLibrary ? groups.cutRows(rows) : pass,
        paste: () => inLibrary ? groups.paste() : pass,
        // A print isn't copied: its copies are a number on its page, and another way up or material is a change to it
        copy: () => inLibrary ? win.say("A print isn't copied: + − on its page prints copies of it; x and v move it") : pass
    }, both)
    navDoes: Object.assign({
        open: () => win.toList(),
        back: () => win.toList(),
        panes: () => win.toList(),
        close: () => win.toList()
    }, both)

    readonly property var ownBoth: ({
        t: () => win.show("templates"),
        "⇧S": () => {
            if (store.waiting && !store.printing) actions.cancelWaiting()
            else if (at === "printing" && !inSidebar) actions.askStop()
        },
        "⇧J": () => select("⇧↓", inSidebar),
        "⇧K": () => select("⇧↑", inSidebar)
    })
    navOwn: ownBoth
    own: Object.assign({
        "⏎": () => {
            if (at === "page") actions.printIt(subject(), draft)
            else if (at === "template") templatePage.go()
            else return pass
        },
        // Held in from the sidebar, → stops at the list: a repeat opens nothing (the library's print it does)
        "→": e => { if (!e.isAutoRepeat || at === "library") return pass },
        "⌘⏎": () => { if (at === "template") templatePage.save(false) },
        p: () => printPicked(),
        Space: e => {
            if (e.isAutoRepeat) return
            if (at === "printing") actions.pauseOrGo()
            else if (at === "history") history.look(history.index)      // as Files' Quick Look (#5523)
        },
        w: () => { if (at === "printing") actions.toggleWatch() },
        // ⌘G groups, ⌘⇧G ungroups, as in Figma and Keynote (#5462)
        "⌘G": () => groupKey(false),
        "⌘⇧G": () => groupKey(true),
        // The Menu key or ⇧F10: the right click's menu
        Menu: () => openMenu(),
        "⇧F10": () => openMenu(),
        // A print's page, and a template's
        "+": () => copies(1),
        "=": () => copies(1),               // + without Shift (US)
        "-": () => copies(-1),
        m: () => { if (at === "page") page.pickModel() },
        "⇧M": () => { if (at === "page") page.editMaterial(draft.material) },
        "⇧H": () => { if (at === "page") page.toHistory() },
        e: () => { if (at === "page") win.changeFields(subject()); else if (at === "template") templatePage.focusFirst() },
        "0": () => { const on = shownPage(); if (on) on.lookAgain() },
        f: () => { const on = shownPage(); if (on) on.enlarge() }
    }, ownBoth)
    ownRepeats: ["s", "+", "=", "-", "⇧J", "⇧K"]

    function shownPage() { return at === "page" ? page : at === "template" ? templatePage : null }
    function copies(d) { if (at === "page") draft.setCopies(draft.copies + d) }
    function sayGroup(p) { win.say("Open " + p.name + " for its prints, or ⌘⇧G to ungroup it") }
    function goBack() {
        if (at === "page") win.closePage()
        else if (at === "template") win.closeTemplate()
        else if (at === "history" && history.only) history.showAll()        // a model's only (#5442): all of them first
        else if (at === "library" && store.group) store.closeGroup()
        else win.toSidebar()
    }
    function printPicked() {
        const p = subject()
        if (at === "history") win.againFromHistory(history.current)
        else if (at !== "library") return
        else if (printMarks.count) library.printMarked()
        else if (p && p.kind === "group") sayGroup(p)
        else actions.printIt(p, null)
    }
    // Ctrl ↑ ↓: the keys stay where they were, in the sidebar or the list. At its end nothing changes: show() would close
    // the page
    function stepView(d) {
        const i = clamp(navIndex + d, navCount), side = inSidebar
        if (i === navIndex) return
        win.show(win.views[i].id)
        if (side) win.toSidebar()
    }
    // ⌘G: Group… for the marked ones, or the picked one. ⌘⇧G: a group's row taken apart; prints out of their group
    function groupKey(shift) {
        if (!inLibrary) return
        const some = printMarks.count > 0, p = store.current, on = targets()
        if (!on.length) return
        if (!shift) {
            if (!some && p.kind === "group") win.say(p.name + " is a group already: open it, or mark prints to group")
            else groups.group(on)
        }
        else if (!some && p.kind === "group") groups.ungroup(p.name)
        else if (groups.prints(on).some(x => x.group)) groups.takeOut(on)
        else win.say(on.length === 1 ? on[0].name + " is in no group" : "None of them is in a group")
    }
    function openMenu() {
        if (at === "page") { page.openMaterialMenu(); return }      // #5526
        const row = inLibrary && store.index >= 0 ? library.list.itemAtIndex(store.index) : null
        if (row) library.menu.at(row, store.current, Qt.point(40, row.height))
    }
}
