import QtQuick

// The window's keys (their sheet: KeyHelp.qml), where no field or panel has the keyboard: the shared ones first, then
// those of what is on show: the sidebar, the library, a print's page, the print under way.
QtObject {
    id: keys
    required property var app
    required property var store
    required property var draft
    required property var actions
    required property var marks             // LibraryMarks
    required property var library           // LibraryView
    required property var history           // HistoryView
    required property var page              // ModelPage
    required property var templates         // TemplatesView
    required property var templatePage      // TemplatePage
    required property var designs           // Designs
    required property var groups            // GroupActions

    property bool gPending: false           // g starts a pair, as in every app: gg the first
    property Timer gTimer: Timer { interval: 800; onTriggered: keys.gPending = false }

    function handle(e) {
        const k = e.key, t = e.text
        const ctrl = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
        // A held ⌘⌫ trashes once: its repeats (keyd's real key, or send_shortcut's lost release) would go on down the list (#4806)
        if (ctrl && k === Qt.Key_Backspace && e.isAutoRepeat) { e.accepted = true; return }
        const gg = gPending && t === "g"
        gPending = false
        const d = k === Qt.Key_Down || (k === Qt.Key_J && !ctrl) ? 1 : k === Qt.Key_Up || (k === Qt.Key_K && !ctrl) ? -1 : 0
        const enter = k === Qt.Key_Return || k === Qt.Key_Enter
        const back = t === "h" || k === Qt.Key_Left || k === Qt.Key_Escape
        const on = t === "l" || k === Qt.Key_Right || t === "o" || enter
        // The print the letters are about: the page's, or the library's picked one
        const p = app.view !== "library" ? null : app.pageOpen ? store.find(draft.printId) : store.current
        const shift = (e.modifiers & Qt.ShiftModifier) !== 0
        const inList = app.view === "library" && !app.pageOpen && !app.inSidebar
        const marked = inList && marks.count > 0            // the letters are about the marked ones
        e.accepted = true
        // ⌘⌫ and ⌘A come as Ctrl or Meta; every other key with them is a Shortcut's or nobody's
        if (ctrl) {
            if (enter && app.view === "templates" && app.templateOpen && !app.inSidebar) { if (!e.isAutoRepeat) templatePage.save(false) }
            else if (k === Qt.Key_Backspace && app.view === "templates" && !app.templateOpen && !app.inSidebar) designs.trash(templates.picked)
            else if (k === Qt.Key_Backspace && marked) actions.trashAll(marks.prints)
            else if (k === Qt.Key_Backspace && p && p.kind !== "group" && !app.inSidebar) actions.trash(p)
            else if (k === Qt.Key_A && inList) marks.all()
            else if (d) stepView(d)                 // Ctrl ↑ ↓, the sidebar's row before or after, as in every app (#5667)
            // ⌘G groups, ⌘⇧G ungroups, as in Figma and Keynote (#5462); G alone and ⇧G are the shared keys' (gg, last)
            else if (k === Qt.Key_G && inList) { if (!e.isAutoRepeat) groupKey(p, marked, shift) }
            // ⌘X ⌘V as x v (#5531); ⌘C as c
            else if (k === Qt.Key_X && inList) cutKey(p, marked)
            else if (k === Qt.Key_V && inList) { if (!e.isAutoRepeat) groups.paste() }
            else if (k === Qt.Key_C && inList) copyKey()
            else e.accepted = false
            return
        }
        if (t.length === 1 && t >= "1" && t <= "9") { const v = app.views[Number(t) - 1]; if (v) app.show(v.id) }
        else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) { if (app.inSidebar) app.toList(); else app.toSidebar() }
        else if (t === "n") app.makeNew()
        else if (t === "/") app.toSearch()
        else if (t === "t") app.show("templates")
        else if (t === "S" && store.waiting && !store.printing) { if (!e.isAutoRepeat) actions.cancelWaiting() }
        else if (app.inSidebar) sidebar(e, d, gg, on, back)
        else if (app.view === "printing") onPrinting(e, back)
        else if (app.view === "templates") onTemplates(e, d, gg, enter, on, back)
        else if (app.view === "history") onHistory(e, d, gg, on, back)
        // A held d trashes once: its repeats would trash the next prints as the list moves on, and lose the Undo (#4790)
        else if (marked && (t === "d" || k === Qt.Key_Delete)) { if (!e.isAutoRepeat) actions.trashAll(marks.prints) }
        else if (marked && t === "p") { if (!e.isAutoRepeat) library.printMarked() }
        else if (marked && k === Qt.Key_Escape) marks.clear()
        else if (inList && k === Qt.Key_Escape && groups.uncut()) {}
        // x cuts the marked ones or the picked one, v moves them where the list is (#5531; GroupActions)
        else if (inList && t === "x") cutKey(p, marked)
        else if (inList && t === "v") { if (!e.isAutoRepeat) groups.paste() }
        else if (inList && t === "c") copyKey()
        else if (inList && (k === Qt.Key_Menu || k === Qt.Key_F10 && shift)) openMenu()
        else if (inList && t === "s") marks.toggle()
        else if (inList && (t === "J" || k === Qt.Key_Down && shift)) marks.markMove(1)
        else if (inList && (t === "K" || k === Qt.Key_Up && shift)) marks.markMove(-1)
        // A group's row (#5455): r renames the group; what is done to its prints is done in its list
        else if (inList && p && p.kind === "group" && (t === "r" || k === Qt.Key_F2)) { if (!e.isAutoRepeat) groups.rename(p.name) }
        else if (inList && p && p.kind === "group" && (t === "d" || t === "p" || k === Qt.Key_Delete)) app.say("Open " + p.name + " for its prints, or ⌘⇧G to ungroup it")
        else if (t === "r" || k === Qt.Key_F2) { if (!e.isAutoRepeat) actions.rename(p) }
        else if (t === "d" || k === Qt.Key_Delete) { if (!e.isAutoRepeat) actions.trash(p) }
        else if (app.pageOpen) onPage(e, d, enter, back)
        else if (d) store.pickAt(app.look.stepFrom(library.list, store.index, d))
        else if (gg || k === Qt.Key_Home) store.pickAt(0)
        else if (t === "g") { gPending = true; gTimer.restart() }
        else if (t === "G" || k === Qt.Key_End) store.pickAt(store.shown.length - 1)
        else if (on) { if (p && p.kind === "group") store.openGroup(p.name); else if (p) app.openPrint(p.id) }
        else if (t === "p") actions.printIt(p, null)
        else if (k === Qt.Key_Escape && store.query) store.search("")
        else if (back && store.group) store.closeGroup()
        else if (back && k !== Qt.Key_Escape) app.toSidebar()
        else e.accepted = false
    }
    // ⌘G: Group… for the marked ones, or the picked one. ⌘⇧G: a group's row taken apart; prints out of their group
    function groupKey(p, marked, shift) {
        const rows = marked ? marks.prints : p ? [p] : []
        if (!rows.length) return
        if (!shift) {
            if (!marked && p.kind === "group") app.say(p.name + " is a group already: open it, or mark prints to group")
            else groups.group(rows)
        }
        else if (!marked && p.kind === "group") groups.ungroup(p.name)
        else if (groups.prints(rows).some(x => x.group)) groups.takeOut(rows)
        else app.say(rows.length === 1 ? p.name + " is in no group" : "None of them is in a group")
    }
    function cutKey(p, marked) { groups.cutRows(marked ? marks.prints : p ? [p] : []) }
    // A print isn't copied: its copies are a number on its page, and another way up or material is a change to it
    function copyKey() { app.say("A print isn't copied: + − on its page prints copies of it; x and v move it") }
    // The Menu key or ⇧F10: the right click's menu, under the picked row
    function openMenu() {
        const row = store.index >= 0 ? library.list.itemAtIndex(store.index) : null
        if (row) library.menu.at(row, store.current, Qt.point(40, row.height))
    }
    function viewBy(d) { return app.views[Math.max(0, Math.min(app.views.length - 1, app.views.findIndex(v => v.id === app.view) + d))].id }
    function sidebar(e, d, gg, on, back) {
        if (d) app.view = viewBy(d)
        else if (gg || e.key === Qt.Key_Home) app.view = app.views[0].id
        else if (e.text === "g") { gPending = true; gTimer.restart() }
        else if (e.text === "G" || e.key === Qt.Key_End) app.view = app.views[app.views.length - 1].id
        else if (on || back) app.toList()
        else e.accepted = false
    }
    // The keys stay where they were, in the sidebar or the list. At its end nothing changes: show() would close the page
    function stepView(d) {
        const id = viewBy(d), side = app.inSidebar
        if (id === app.view) return
        app.show(id)
        if (side) app.toSidebar()
    }
    function onPrinting(e, back) {
        if (back) app.toSidebar()
        else if (e.key === Qt.Key_Space) { if (!e.isAutoRepeat) actions.pauseOrGo() }
        else if (e.text === "S") actions.askStop()
        else if (e.text === "w") actions.toggleWatch()
        else e.accepted = false
    }
    // On a template's page with its settings closed (TemplatePage); in them the keys are its fields' (TemplateForm)
    function onTemplates(e, d, gg, enter, on, back) {
        if (app.templateOpen) {
            if (enter) { if (!e.isAutoRepeat) templatePage.go() }
            // Settings open with the keys out of them (Claude and back): Esc closes it first
            else if (e.key === Qt.Key_Escape && templatePage.settingsOpen) templatePage.closeSettings()
            else if (back) app.closeTemplate()
            else if (d || e.text === "e") templatePage.focusFirst()
            else if (e.text === "0") templatePage.lookAgain()
            else if (e.text === "f") { if (!e.isAutoRepeat) templatePage.enlarge() }
            else e.accepted = false
        }
        else if (d) templates.pickAt(app.look.stepFrom(templates.list, templates.index, d))
        else if (gg || e.key === Qt.Key_Home) templates.pickAt(0)
        else if (e.text === "g") { gPending = true; gTimer.restart() }
        else if (e.text === "G" || e.key === Qt.Key_End) templates.pickAt(templates.list.count - 1)
        else if (on) { if (!e.isAutoRepeat) templates.openPicked() }
        else if (e.text === "r" || e.key === Qt.Key_F2) { if (!e.isAutoRepeat) designs.rename(templates.picked) }
        else if (e.text === "d" || e.key === Qt.Key_Delete) { if (!e.isAutoRepeat) designs.trash(templates.picked) }
        else if (e.key === Qt.Key_Escape) app.show("library")
        else if (back) app.toSidebar()
        else e.accepted = false
    }
    // History (#5441): ⏎ the model's page, p prints it again, Space its picture big; nothing there is renamed or trashed
    function onHistory(e, d, gg, on, back) {
        if (d) history.pickAt(app.look.stepFrom(history.list, history.index, d))
        else if (gg || e.key === Qt.Key_Home) history.pickAt(0)
        else if (e.text === "g") { gPending = true; gTimer.restart() }
        else if (e.text === "G" || e.key === Qt.Key_End) history.pickAt(history.rows.length - 1)
        else if (on) { if (!e.isAutoRepeat) app.openFromHistory(history.current) }
        else if (e.text === "p") { if (!e.isAutoRepeat) app.againFromHistory(history.current) }
        else if (e.key === Qt.Key_Space) { if (!e.isAutoRepeat) history.look(history.index) }     // as Files' Quick Look (#5523)
        else if (back && history.only) history.showAll()       // a model's only (#5442): Esc shows them all first
        else if (back) app.toSidebar()
        else e.accepted = false
    }
    function onPage(e, d, enter, back) {
        if (enter) { if (!e.isAutoRepeat) actions.printIt(store.find(draft.printId), draft) }
        else if (back) app.closePage()
        else if (d) draft.stepMaterial(d)
        else if (e.text === "+" || e.text === "=") draft.setCopies(draft.copies + 1)        // = is + without Shift (US)
        else if (e.text === "-") draft.setCopies(draft.copies - 1)
        else if (e.text === "m") page.pickModel()
        else if (e.text === "M") page.editMaterial(draft.material)
        else if (e.key === Qt.Key_Menu || e.key === Qt.Key_F10 && (e.modifiers & Qt.ShiftModifier)) page.openMaterialMenu()     // #5526
        else if (e.text === "e") app.changeFields(store.find(draft.printId))
        else if (e.text === "0") page.lookAgain()
        else if (e.text === "f") { if (!e.isAutoRepeat) page.enlarge() }
        else if (e.text === "H") page.toHistory()
        else e.accepted = false
    }
}
