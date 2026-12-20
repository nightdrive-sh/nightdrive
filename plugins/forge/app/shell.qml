import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Forge, Nightdrive's window for 3D printing (#4469): a model in, its material, how many, Print. The library of prints
// beside the sidebar (LibraryView), one of them on a page in its place (ModelPage: the bed in 3D and the choices), and
// the print under way (PrintingView). nightforge does the work (lib/cli.py): the window runs it and shows what it says
// (Store, Draft, Actions). This file holds the window together: what shows, the narrow window's turns, the panels.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Forge"
        implicitWidth: 1080
        implicitHeight: 720
        color: c.bg
        onClosed: unsent.quit()

        AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as Tasks' (#3977)
        readonly property QtObject look: c
        Store { id: store; onFailed: text => { if (!settingsPanel.saving && !materialPanel.saving) toast.show(text, { danger: true }) } }    // the panel says its own
        Draft { id: draft; store: store }
        Form { id: form; store: store }
        Actions { id: actions; app: win; store: store; toast: toast; prompt: namePanel; stopper: stopPanel }
        Designs { id: designs; app: win; store: store; form: form; toast: toast; prompt: namePanel }
        LibraryMarks { id: marks; store: store }
        GroupActions { id: groups; store: store; marks: marks; toast: toast; prompt: namePanel }
        Together { id: together; c: win.look; app: win; store: store; marks: marks; actions: actions; toast: toast }
        JoinPrints { id: joiner; c: win.look; app: win; store: store; marks: marks; groups: groups; toast: toast }
        Camera { id: camera; store: store; wanted: readyPanel.visible || printingView.visible }
        Connections { target: store; function onPrintsChanged() { actions.lookForFinished() } function onLoadedChanged() { actions.lookForFinished() } }
        // No panel, menu or field has the keyboard: one that comes up by itself takes no letter meant for another
        readonly property bool atEase: content.activeFocus
        onAtEaseChanged: Qt.callLater(actions.lookForFinished)
        KeyHelp { id: keyHelp }
        WindowKeys { id: keys; app: win; store: store; draft: draft; actions: actions; marks: marks; library: library; history: history; page: page; templates: templates; templatePage: desk.page; designs: designs; groups: groups }

        // --- What shows: a view of the sidebar, and over the library one print's page ---
        readonly property var views: [{ id: "library", label: "Library", glyph: "library" }, { id: "templates", label: "Templates", glyph: "shapes" },
                                     { id: "history", label: "History", glyph: "history" }]
            .concat(store.printing ? [{ id: "printing", label: "Printing", glyph: "printer" }] : [])
        property string view: "library"
        property bool pageOpen: false
        Connections { target: store; function onPrintingChanged() { if (!store.printing) actions.stopping = false; if (!store.printing && win.view === "printing") win.view = "library" } }
        // The sidebar's row or its key: Library always goes to the library's front page, a group left open there
        // closed with its row picked, so j/k go on from it (#5533), as Deck's sections start from their top
        function show(id) { view = id; pageOpen = false; templateOpen = false; pageFrom = ""; if (id === "library") store.closeGroup(); history.showAll(); toList() }
        onViewChanged: if (view === "templates") form.read()      // OpenSCAD may be there by now

        // A template's page, over the templates; p: the print whose fields they are, and which is gone back to
        property bool templateOpen: false
        function openTemplate(id, p) {
            if (!form.open(id, p)) return
            view = "templates"; pageOpen = false; templateOpen = true
            // Beside the user's own, where both have room; at Forge's it comes with ⌘J
            designs.shown = form.template.own && !p && desk.both
            toList()
            // A print's fields open at once, to be changed; a template's page opens on its model, Settings or e for them
            if (!form.template.fields.length) desk.show(true); else if (p) desk.page.focusFirst()
        }
        // A new one with Claude: the empty bed, and what is written makes it
        function beginDesign() { form.blank(); view = "templates"; pageOpen = false; templateOpen = true; toList(); desk.show(true) }
        function makeNew() { if (view === "templates" && !form.printId) beginDesign(); else actions.choose() }
        function changeFields(p) {
            if (p && p.template) form.read(() => { if (pageOpen && draft.printId === p.id) openTemplate(p.template.id, p) })
        }
        function closeTemplate() {
            const id = form.printId
            templateOpen = false
            if (id && store.find(id)) openPrint(id); else toList()
        }
        // Its print is in the library: on to its page, and to the question about the bed when it is to be printed
        function templateDone(p, printIt) {
            const changed = form.printId !== ""
            store.search("")
            store.keepRow(p)
            templateOpen = false
            openPrint(p.id)
            if (printIt) actions.printIt(store.find(p.id), draft)
            else toast.show(changed ? (p.changed ? "Changed " + p.name : "Nothing to change") : p.new ? "Added " + p.name : p.name + " was in the library already")
        }
        function openPrint(id) { store.show(id); draft.open(id); store.readMaterials(); view = "library"; pageOpen = true; pageFrom = ""; toList() }
        // From History (#5441) a print's page goes back there; a deleted model has no page to open
        property string pageFrom: ""
        function openFromHistory(h) {
            if (!h) return
            if (h.deleted || !store.find(h.id)) { toast.show(h.name + " was deleted"); return }
            openPrint(h.id)
            pageFrom = "history"
        }
        function againFromHistory(h) {
            if (!h) return
            if (h.deleted || !store.find(h.id)) toast.show(h.name + " was deleted", { danger: true })
            else actions.printIt(store.find(h.id), null)
        }
        // From a model's page (#5442): History with only its prints, h's picked (null: the latest)
        function historyOf(h) {
            const p = store.find(draft.printId)
            if (!p) return
            view = "history"; pageOpen = false; templateOpen = false; pageFrom = ""
            history.show(p.id, p.name, h ? h.at : 0)
            toList()
        }
        function closePage() { pageOpen = false; if (pageFrom) view = pageFrom; pageFrom = ""; toList() }
        function say(text) { toast.show(text) }
        // A print went to the trash: its page goes too, and the list picks the next
        function gone(id) { if (draft.printId === id) closePage() }

        // Claude beside the library and a print's page (#5403): ⌘J there, the template's own on the templates (TemplateDesk)
        property bool modelClaude: false
        readonly property bool claudeBeside: modelClaude && modelChat.can && view === "library"
        function showModelClaude(on) {
            modelClaude = on
            if (on) { view = "library"; Qt.callLater(modelChat.focusForward) }
            else toList()
        }
        function turnClaude() {
            if (view === "templates") desk.turn()
            else modelChat.turn(claudeBeside, on => showModelClaude(on))
        }

        // One panel at a time: what was asked is let go, and a finished print is asked about again after
        function openSettings() { actions.answered(false); actions.stopping = false; actions.finished = null; settingsPanel.open() }

        // --- Where the keys are: the list (or the page), the sidebar, the search ---
        property bool inSidebar: false
        function toList() { inSidebar = false; listOpen = false; content.forceActiveFocus() }
        function toSidebar() { inSidebar = true; if (onePane) listOpen = true; else sidebarChoice = null; content.forceActiveFocus() }
        function toSearch() { show("library"); library.search.forceActiveFocus() }

        // Below onePaneMax the sidebar and the page take turns, as in Garage; ⌘B shows and hides it, in a wide one too
        readonly property int onePaneMax: 640
        readonly property bool onePane: width < onePaneMax
        property var sidebarChoice: null            // ⌘B's, in a wide window
        property bool listOpen: false               // in one pane: the sidebar shows instead of the page
        readonly property bool sidebarShown: onePane ? listOpen : sidebarChoice !== null ? sidebarChoice : true
        onOnePaneChanged: { listOpen = false; inSidebar = false }
        function toggleSidebar() {
            if (sidebarShown) { if (!onePane) sidebarChoice = false; toList() }
            else toSidebar()
        }

        IpcHandler {
            target: "forge"
            function refresh(): void { store.refresh(); store.readStatus() }
            function open(id: string): void { win.openPrint(id) }
            function again(id: string): void { settingsPanel.close(); actions.printAgain(id) }    // asks about the bed: ReadyPanel
            function add(paths: string): void { actions.add(paths.split("\n").filter(p => p)) }     // a path a line
            function openSettings(): void { win.openSettings() }                     // the kit's `nightforge settings`
            function result(id: string): void { actions.showResult(id) }       // how it came out: DonePanel
        }

        Shortcut { sequence: "Ctrl+Q"; onActivated: unsent.quit() }
        Shortcut { sequences: ["Ctrl+N", "Meta+N"]; onActivated: win.makeNew() }
        Shortcut { sequences: ["Ctrl+F", "Meta+F"]; onActivated: win.toSearch() }
        Shortcut { sequences: ["Ctrl+,", "Meta+,"]; onActivated: win.openSettings() }
        Shortcut { sequences: ["Ctrl+B", "Meta+B"]; onActivated: win.toggleSidebar() }
        Shortcut { sequences: ["Ctrl+J", "Meta+J"]; onActivated: win.turnClaude() }
        Shortcut { sequences: ["Ctrl+Z", "Meta+Z"]; onActivated: toast.act() }      // the toast's Undo

        // Under the content, so Claude's pane takes what is dropped on it: a DropArea above would take it all
        DropArea {
            id: dropper
            anchors.fill: parent
            enabled: !namePanel.visible && !readyPanel.visible && !stopPanel.visible && !donePanel.visible && !settingsPanel.visible && !materialPanel.visible && !materialMenu.shown
            keys: ["text/uri-list"]
            onDropped: e => actions.drop(e)
        }
        RowLayout {
            id: content          // what a panel turns off while it shows (AppPanel.behind)
            anchors.fill: parent
            spacing: 0
            focus: true
            Keys.onPressed: e => {
                win.look.moved(e)                  // Tab and the arrows show the keys' frame (AppPointer)
                sheet.pressed(e)
                if (!e.accepted) keys.handle(e)
            }
            AppPointer { c: win.look }             // the pointer hides the keys' frame

            Sidebar {
                visible: win.sidebarShown
                Layout.preferredWidth: win.onePane ? -1 : win.width < 900 ? 190 : 230
                Layout.fillWidth: win.onePane
                c: win.look
                app: win
                store: store
            }
            Item {
                visible: !(win.onePane && win.listOpen)
                Layout.fillWidth: true
                Layout.fillHeight: true
                // Beside Claude where both have room, else Claude alone (#5403)
                readonly property bool both: width >= 620
                readonly property real besideWidth: win.claudeBeside && both ? Math.round(width * 0.56) : width
                LibraryView {
                    id: library
                    visible: win.view === "library" && !win.pageOpen && (parent.both || !win.claudeBeside)
                    anchors.left: parent.left; anchors.top: parent.top; anchors.bottom: bar.top
                    width: parent.besideWidth
                    claudeButton: modelChat.can && !win.claudeBeside
                    asks: modelChat.ask !== null
                    onToClaude: win.showModelClaude(true)
                    c: win.look
                    app: win
                    store: store
                    actions: actions
                    marks: marks
                    together: together
                    joiner: joiner
                    groups: groups
                }
                ModelPage {
                    id: page
                    visible: win.view === "library" && win.pageOpen && (parent.both || !win.claudeBeside)
                    anchors.left: parent.left; anchors.top: parent.top; anchors.bottom: bar.top
                    width: parent.besideWidth
                    claudeButton: modelChat.can && !win.claudeBeside
                    asks: modelChat.ask !== null
                    onToClaude: win.showModelClaude(true)
                    c: win.look
                    store: store
                    draft: draft
                    actions: actions
                    leftOver: together.leftOver && together.leftOver.id === draft.printId ? together.leftOver.text : ""
                    preview: preview
                    onBack: win.closePage()
                    onLeave: win.toList()
                    onChange: win.changeFields(store.find(draft.printId))
                    onHistory: h => win.historyOf(h)
                    onEditMaterial: id => materialPanel.open(id)
                    onMaterialMenu: (id, row, pos) => materialMenu.at(row, id, pos)
                }
                // A card with room around it, as the template's
                ModelChat {
                    id: modelChat
                    visible: win.claudeBeside
                    anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: bar.top
                    anchors.topMargin: 14; anchors.bottomMargin: 14; anchors.rightMargin: 14
                    width: (parent.both ? parent.width - parent.besideWidth : parent.width) - (parent.both ? 14 : 28)
                    c: win.look
                    app: win
                    store: store
                    draft: draft
                    marks: marks
                    toast: toast
                    joiner: joiner
                    onHide: win.showModelClaude(false)
                    onLeave: win.toList()
                }
                TemplatesView {
                    id: templates
                    visible: win.view === "templates" && !win.templateOpen
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: bar.top
                    c: win.look
                    app: win
                    form: form
                }
                TemplateDesk {
                    id: desk
                    visible: win.view === "templates" && win.templateOpen
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: bar.top
                    c: win.look
                    store: store
                    form: form
                    designs: designs
                    toast: toast
                    preview: preview
                    onLeave: win.toList()
                    onBack: win.closeTemplate()
                    onDone: (p, printIt) => win.templateDone(p, printIt)
                }
                HistoryView {
                    id: history
                    visible: win.view === "history"
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: bar.top
                    c: win.look
                    app: win
                    store: store
                }
                PrintingView {
                    id: printingView
                    visible: win.view === "printing"
                    anchors.fill: parent
                    c: win.look
                    store: store
                    actions: actions
                    camera: camera
                }
                WaitingBar {
                    id: waitingBar
                    visible: store.waiting !== null && !store.printing
                    height: visible ? implicitHeight : 0
                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                    c: win.look
                    store: store
                    onCancelled: actions.cancelWaiting()
                }
                PrintBar {
                    id: bar
                    visible: store.printing && win.view !== "printing"
                    height: visible ? implicitHeight : 0
                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: waitingBar.top
                    c: win.look
                    store: store
                    onClicked: win.show("printing")
                }
            }
        }

        // A model dropped anywhere on the window is added; on Claude, it is talked over first (ModelChat's own drop)
        Rectangle {
            anchors.fill: parent; anchors.margins: 8
            visible: dropper.containsDrag
            radius: 14
            color: c.scrim
            border.width: 2; border.color: c.primary
            Text {
                anchors.centerIn: parent
                text: "Add it to the library"
                font.family: c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
                color: c.title
            }
        }

        // The model alone, full screen (f, or the button on a page's 3D view): over the window, under its panels, declared
        // after it and before them
        Preview { id: preview; anchors.fill: parent; c: win.look }

        AppPrompt { id: namePanel; behind: content; c: win.look; onClosed: content.forceActiveFocus() }
        // The keys go back to the page as one closes, before another opens (Print again)
        ReadyPanel { id: readyPanel; behind: content; c: win.look; store: store; actions: actions; camera: camera; onVisibleChanged: if (!visible) content.forceActiveFocus() }
        DonePanel { id: donePanel; behind: content; c: win.look; store: store; actions: actions; onVisibleChanged: if (!visible) content.forceActiveFocus() }
        SettingsPanel { id: settingsPanel; behind: content; c: win.look; store: store; toast: toast; onVisibleChanged: if (!visible) content.forceActiveFocus() }
        MaterialPanel { id: materialPanel; behind: content; c: win.look; store: store; toast: toast; onSaved: draft.sliceAgain(); onVisibleChanged: if (!visible) content.forceActiveFocus() }
        // A material's row's menu (#5526), its Delete question over the window as the panels'
        MaterialMenu { id: materialMenu; anchors.fill: parent; app: win; store: store; draft: draft; prompt: namePanel; panel: materialPanel; toast: toast; behind: content; onShownChanged: if (!shown && !materialPanel.visible && !namePanel.visible) content.forceActiveFocus() }
        AppConfirm {
            id: stopPanel
            behind: content
            visible: actions.stopping
            c: win.look
            action: "Stop"; glyph: "square"
            onAnswered: ok => actions.stopAnswered(ok)
            onVisibleChanged: if (!visible) content.forceActiveFocus()
        }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    // Where the window is, kept over a reload on save: the print picked, its page, the search
    AppKeep {
        name: "forge"
        state: ({ picked: store.picked, group: store.group, page: win.pageOpen, view: win.view, template: win.templateOpen ? designs.id : "", query: store.query, marks: Object.keys(marks.ids), sidebar: win.sidebarChoice, claude: win.modelClaude })
        onLoaded: k => {
            if (!k) return
            store.query = k.query || ""
            store.group = k.group || ""
            store.picked = k.picked || ""
            marks.only(k.marks || [])
            win.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
            win.modelClaude = !!k.claude
            if (k.page && k.picked) win.openPrint(k.picked)
            win.view = k.view || "library"
            if (k.template) form.read(() => win.openTemplate(k.template, null))
        }
    }
    // What is written to a model's Claude and not sent, on disk until it is (#5048)
    AppDraft {
        id: unsent
        name: "forge"
        value: desk.chat.unsent
        put: saved => { desk.chat.putBack(saved); return true }
        onFailed: why => toast.show(why, { danger: true })
    }
    // …and to Claude beside the models
    AppDraft {
        name: "forge-models"
        value: modelChat.unsent
        put: saved => { modelChat.putBack(saved); return true }
        onFailed: why => toast.show(why, { danger: true })
    }
    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
