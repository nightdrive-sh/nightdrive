import QtQuick
import Quickshell
import qs.kit

// Where Forge is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the view, the library's group,
// search, marks and picked print, a print's page or a template's with its fields as typed, History's picked print, and
// each list's scroll. After the user closed the window only the view stays. The library is read first; a print or a
// template that is gone leaves its list. Putting a place back prints nothing.
Scope {
    id: root
    required property var win               // shell.qml's window
    required property var store
    required property var draft
    required property var form
    required property var marks
    required property var designs
    required property var library
    required property var history
    required property var templates
    required property var page              // ModelPage
    required property var desk              // TemplateDesk
    readonly property bool live: place.live
    property var kept: null
    // Printing's view is there only while something prints, which the printer tells later: until then the library
    property bool wantPrinting: false
    readonly property string view: wantPrinting && win.view === "library" && !win.pageOpen ? "printing" : win.view

    function close() { place.close() }
    function leave() { place.leave() }

    KeepScroll { id: libraryScroll; view: root.library.list; ids: root.store.shown.map(p => p.id); of: root.store.group + "/" + root.store.query }
    KeepScroll { id: historyScroll; view: root.history.list; ids: root.history.rows.map(r => r.id + " " + r.at); of: root.history.only }
    KeepScroll { id: templatesScroll; view: root.templates.list; ids: root.templates.rows.map(r => r.t.id || "") }
    KeepScroll { id: pageScroll; view: root.page.view; of: root.draft.printId }

    AppPlace {
        id: place
        name: "forge"
        wait: true
        rest: ({ view: root.view })
        state: {
            const w = root.win, s = root.store, f = root.form, h = root.history
            return {
                view: root.view, sidebar: w.sidebarChoice, claude: w.modelClaude,
                query: s.query, group: s.group, picked: s.picked, marks: Object.keys(root.marks.ids), scroll: libraryScroll.place,
                page: w.pageOpen ? { print: root.draft.printId, from: w.pageFrom, scroll: pageScroll.place } : null,
                template: w.templateOpen ? { id: f.template ? f.template.id : "", print: f.printId, values: f.values,
                                             settings: root.desk.page.settingsOpen, claude: root.designs.shown } : null,
                templates: { picked: root.templates.pickedId, scroll: templatesScroll.place },
                history: { only: h.only, name: h.onlyName, at: h.wantAt || (h.current ? h.current.at : 0), scroll: historyScroll.place }
            }
        }
        onLoaded: k => {
            if (!k) { place.done(); return }
            root.kept = k
            root.win.sidebarChoice = typeof k.sidebar === "boolean" ? k.sidebar : null
            if (k.view === "templates" || k.view === "history") root.win.view = k.view
            root.wantPrinting = k.view === "printing"
            root.putBack()
        }
    }
    Connections { target: root.store; function onLoadedChanged() { Qt.callLater(root.putBack) } }
    Connections {
        target: root.store
        enabled: root.wantPrinting
        function onPrinterChanged() {
            // Not over a page opened meanwhile, nor another view
            const there = root.wantPrinting && root.store.printing && root.win.view === "library" && !root.win.pageOpen
            root.wantPrinting = false
            if (there) root.win.view = "printing"
        }
    }

    // Nor over the user's own doings in the library meanwhile
    Connections {
        target: root.store
        enabled: root.wantPrinting && place.live
        function onQueryChanged() { root.wantPrinting = false }
        function onGroupChanged() { root.wantPrinting = false }
        function onPickedChanged() { root.wantPrinting = false }
    }

    function putBack() {
        const k = kept, w = win, s = store
        if (!k || !s.loaded) return
        kept = null
        // Somewhere else already (`nightforge view`, a click, a search): that is where the window is
        if (w.pageOpen || w.templateOpen || s.query || w.view !== (k.view || "library") && !(k.view === "printing" && w.view === "library")) { place.done(); return }
        w.modelClaude = !!k.claude
        s.query = k.query || ""
        s.group = s.prints.some(p => p.group === k.group) ? k.group : ""
        if (s.shown.some(p => p.id === k.picked)) s.picked = k.picked
        marks.only((k.marks || []).filter(id => s.find(id)))
        libraryScroll.resume(k.scroll)
        const h = k.history, t = k.templates
        if (h && (h.at || h.only) && w.view === "history") {
            history.show(h.only || "", h.name || "", h.at || 0)
            historyScroll.resume(h.scroll)
        }
        if (t) {
            templates.pickedId = t.picked || ""
            templates.rowsChanged()                 // it picks the row by that, now or as the templates come
            templatesScroll.resume(t.scroll)
        }
        if (k.page && w.view === "library" && s.find(k.page.print)) {
            const picked = s.picked, group = s.group
            w.openPrint(k.page.print)
            s.group = group; s.picked = picked
            w.pageFrom = k.page.from || ""
            pageScroll.resume(k.page.scroll)
        }
        if (k.template) openTemplate(k.template)
        else place.done()
    }
    function openTemplate(t) {
        form.read(() => {
            const w = win, p = t.print ? store.find(t.print) : null
            // Left meanwhile, or a print's that is gone
            if (w.view === "templates" && !w.templateOpen && (p && p.template || !t.print)) {
                if (!t.id) w.beginDesign()
                else w.openTemplate(p ? p.template.id : t.id, p)
                if (w.templateOpen && form.template) {
                    for (const f of form.template.fields) if (t.values && typeof t.values[f.id] === "string") form.set(f.id, t.values[f.id])
                    if (t.settings) desk.page.focusFirst(); else desk.page.closeSettings()
                    designs.shown = !!t.claude
                }
            }
            place.done()
        })
    }
}
