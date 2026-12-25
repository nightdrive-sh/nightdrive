import QtQuick
import "KeyTokens.js" as Tokens

// The shared keys (SharedKeys.js) of a window with a sidebar and a list, done (#5668): an app says what its rows are and what
// can be done to them, by the list's ids, and writes no key code. One in the window's content (its RowLayout, beside
// AppPointer), whose keys come here by themselves; config/quickshell/kit-example is a whole app on it.
//
//   AppKeys {
//       id: keys
//       app: "notes"; c: win.look; sheet: sheet; sidebar: nav; list: view; search: field
//       navCount: folders.length; navIndex: folder; onNavPicked: i => folder = i
//       rows: notes; index: at; onPicked: i => at = i
//       does: ({ open: row => …, "new": () => …, rename: row => …, "delete": rows => … })
//   }
//
// It moves, marks, changes pane and folds the narrow window itself; an id not in `does` does nothing. A function in `does`
// (or `own`) that returns keys.pass leaves the key to what the kit does with it. A key for something else is in `own`, and
// a shared key there only when SharedKeys.js has the app's exception, with why: without one it keeps its shared meaning.
Item {
    id: root
    required property string app                // its name in SharedKeys.js
    required property QtObject c
    required property Item list                 // what has the keys beside the sidebar
    property Item sidebar: null
    property Item sheet: null                   // the KeySheet
    property bool sheetTakes: true              // the key that closes the sheet does nothing else; false: it does its own thing too
    property var sheetKeys: []                  // more keys for the sheet beside ?, from a text field too (Ask Claude's F1)
    property Item search: null                  // an AppSearchField: / ⌘F go there, ⏎ ↓ to the list, Esc empties it too
    property Item goTo: null                    // an AppGoTo: ⌘K opens it, from a text field too; null while a text has ⌘K for a link

    // The list's rows and the one picked. Marks are kept by the rows' `id`
    property var rows: []
    property int count: rows.length
    property int index: -1
    property var view: list                     // the ListView of the rows, to go on from the one pointed at
    signal picked(int index)
    // The sidebar's
    property int navCount: 0
    property int navIndex: -1
    signal navPicked(int index)

    // By SharedKeys' ids. open and rename get the picked row, its index and the key; delete, cut and copy the marked rows,
    // else the picked one, in an array, and the key; move ±1, ends whether the last and the key, views the row's index (the one picked too, to open
    // it anew), paste, panes and search the key ("/", "" for ⌘F). In the sidebar only new, newFolder, undo, claude, reload,
    // settings and search of these work, so d there never deletes the row beside it: navDoes is the sidebar's own, given the
    // index picked there and the key ("" for a ⌘ key). stepView gets ±1 in either
    property var does: ({})
    property var navDoes: ({})
    // The app's own keys, as the sheet writes them ("⇧C", "Ctrl D", "Space"; "gh" is h after a g), given the event; navOwn in the sidebar
    property var own: ({})
    property var navOwn: ({})
    property bool escCloses: false              // Esc in a text field is does.close, not only the way to the list (Chat's panes)
    property var ownRepeats: []                 // those of own (or s, where it marks on down the list) that go on while held, beside `repeats` below; and ids whose
                                                // ⌘ keys do (Studio's held ⌘Z)
    readonly property string pass: "pass"
    // Whether a key, as the sheet writes it (and its event), is taken now: false leaves it be, where what it acts on is out of sight (Home's
    // page under Claude). The sheet's ? and the ⌘ keys that work from anywhere go on
    property var takes: (t, e) => true
    // The rows' names, i => name, where they are in an order one looks a name up in: ⌥ + a letter then goes to the next that
    // starts with it (the plain letters are the keys above). None: ⌥ + a letter does nothing
    property var nameAt: null
    // The window's AppOption, where own has ⌥ + a character ("⌥1"): a Mac layout's ⌥ comes as another character, with no Alt
    property var option: nameAt ? level3 : null
    AppOption { id: level3 }
    // Marks an app keeps itself: { count, rows(), toggle(i), set(i, on), all(), clear() }, rows() the marked ones; marks: false has none
    property var marking: null
    property bool marks: true
    // Come to the list by the keys with no row picked: the first in sight is, unless the app picks its own way
    property var enter: () => { if (count) picked(clamp(c.stepFrom(view, -1, 1), count)) }

    // A narrow window shows the sidebar and the list by turns: visible: keys.navShown, visible: keys.listShown
    property int onePaneMax: 720
    readonly property bool onePane: !!sidebar && Window.width < onePaneMax
    property bool navOpen: false
    property bool sidebarChoice: true
    readonly property bool navShown: onePane ? navOpen : sidebarChoice
    readonly property bool listShown: !(onePane && navOpen)
    // An app whose sidebar never takes the focus says itself when the keys are there (Disk Usage's pane), with no sidebar
    // given: panes, back, open and close in does and navDoes then change it
    property bool inSidebar: !!sidebar && sidebar.activeFocus
    onOnePaneChanged: { const was = inSidebar; navOpen = false; if (was && !navShown) list.forceActiveFocus() }

    function toSidebar() {
        if (!sidebar) return false
        if (onePane) navOpen = true; else sidebarChoice = true
        c.keyboard = true                       // the picked row's frame shows where the keys went
        sidebar.forceActiveFocus()
        return true
    }
    function toList(byKeys) {
        navOpen = false
        list.forceActiveFocus()
        if (byKeys && index < 0) enter()
        return true
    }
    function toggleSidebar() {
        if (!sidebar) return false
        if (onePane) return navOpen ? toList(true) : toSidebar()
        if (inSidebar) list.forceActiveFocus()
        sidebarChoice = !sidebarChoice
        return true
    }

    // The marks ------------------------------------------------------------------------------------------------------
    property var marked: ({})                   // id → true
    function isMarked(row) { return !!row && marked[row.id] === true }
    readonly property var kept: ({
        toggle: i => kept.set(i, !isMarked(rows[i])),
        set: (i, on) => { const m = Object.assign({}, marked); if (on) m[rows[i].id] = true; else delete m[rows[i].id]; marked = m },
        all: () => { const m = {}; for (const r of rows) m[r.id] = true; marked = m },
        clear: () => marked = ({})
    })
    readonly property var marker: !marks ? null : marking || (rows.length ? kept : null)
    readonly property int markedCount: marking ? marking.count : rows.filter(isMarked).length
    function clearMarks() { if (marker) marker.clear() }
    // What the keys act on: the marked rows, else the picked one
    function targets() {
        const m = marking ? marking.rows() : rows.filter(isMarked)
        return m.length ? m : rows[index] ? [rows[index]] : []
    }

    // ⌥ + a letter ---------------------------------------------------------------------------------------------------
    NameJump { id: jumper; nameAt: root.nameAt; count: root.count; index: root.index; onFound: i => root.picked(i) }

    // What a key does ------------------------------------------------------------------------------------------------
    readonly property var anywhere: ["new", "newFolder", "undo", "claude", "reload", "settings", "search", "goto"]
    function clamp(i, n) { return Math.max(0, Math.min(n - 1, i)) }
    function step(d) { if (count) picked(clamp(c.stepFrom(view, index, d), count)) }
    function stepNav(d) { if (navCount) goNav(clamp(navIndex + d, navCount)) }
    // By the keys: the one picked already would only be opened anew
    function goNav(i) { if (i !== navIndex) navPicked(i) }

    function has(id) {
        return !!(does[id] || navDoes[id]) || (id === "search" ? !!search : id === "goto" ? !!goTo : id === "sidebar" ? !!sidebar : id === "jump" ? !!nameAt : id === "select" && !!marker)
    }
    function args(id, t, side) {
        if (id === "move" || id === "stepView") return [/[k↑]$/.test(t) ? -1 : 1]
        if (id === "views") return [Number(t) - 1]
        if (id === "ends") return [t === "⇧g" || t === "End", t]
        if (side) return [navIndex, t]
        if (id === "open" || id === "rename") return [rows[index], index, t]
        if (id === "select" || id === "search" || id === "paste" || id === "panes") return [t]
        return id === "delete" || id === "cut" || id === "copy" ? [targets(), t] : []
    }
    // Whether the meaning id did something: the app's function, else the kit's part
    function act(id, t) {
        const side = inSidebar, f = side ? navDoes[id] || (anywhere.indexOf(id) >= 0 ? does[id] : null) : does[id]
        if (f && f(...args(id, t, side)) !== pass) return true
        return base(id, t, side)
    }
    function base(id, t, side) {
        const d = /[k↑]$/.test(t) ? -1 : 1, last = t === "⇧g" || t === "End"
        switch (id) {
        case "move": side ? stepNav(d) : step(d); return true
        case "ends":
            if (side) { if (navCount) goNav(last ? navCount - 1 : 0) }
            else if (count) picked(last ? count - 1 : 0)
            return true
        case "jump": if (side || !nameAt) return false; jumper.letter(t.slice(1)); return true
        case "open": return side && toList(true)
        case "back": case "panes": return side ? toList(true) : toSidebar()
        case "views": if (Number(t) > navCount) return false; goNav(Number(t) - 1); return true
        case "stepView": if (!navCount) return false; stepNav(d); return true
        case "search": if (!search) return false; navOpen = false; search.forceActiveFocus(); return true
        case "goto": if (!goTo) return false; if (sheet) sheet.shown = false; goTo.show(); return true
        case "select": return select(t, side)
        case "sidebar": return toggleSidebar()
        case "quit": Qt.quit(); return true
        case "close":
            if (side) return toList(true)
            if (marker && markedCount) { clearMarks(); return true }
            if (search && search.text) { search.text = ""; return true }
        }
        return false
    }
    // s marks or lets go and goes on; ⇧↓ ⇧↑ mark on the way, both ends. Where nothing is marked ⇧ changes nothing of ↑ ↓
    function select(t, side) {
        const arrow = t.startsWith("⇧"), d = t === "⇧↑" ? -1 : 1
        if (side || !marker) return arrow && act("move", t)
        if (t === "⌘a") marker.all()
        else {
            if (index < 0 && arrow) return act("move", t)       // nothing to mark on the way from
            if (index < 0) enter()
            if (index < 0) return true
            if (arrow) marker.set(index, true); else marker.toggle(index)
            step(d)
            if (arrow) marker.set(index, true)
        }
        return true
    }

    // The keys -------------------------------------------------------------------------------------------------------
    // own without the shared keys it has no exception for
    function allowed(keys) {
        const out = {}
        for (const k in keys) {
            const t = Tokens.norm(k), id = Tokens.owner(t)
            if (id && !Tokens.excepted(app, t))
                console.error("AppKeys: " + app + " takes " + k + ", the shared key of " + id + ": add an exception with why to SharedKeys.js")
            else out[t] = keys[k]
        }
        return out
    }
    readonly property var ownKeys: allowed(own)
    readonly property var navOwnKeys: allowed(navOwn)

    readonly property var sheetTokens: sheetKeys.map(Tokens.norm)

    // Held, only what moves or scrolls repeats: a held d would delete the next ones too
    readonly property var repeats: /^(j|k|Space|⇧Space|PgUp|PgDn|⌘?⇧?[↑↓←→])$/
    readonly property var ownRepeating: ownRepeats.map(Tokens.norm)
    property bool pending: false                // a g, waiting for its second
    property bool held: false                   // the key now being done is a held one's repeat (Tasks: j stops at the last row)
    Timer { id: wait; interval: 800; onTriggered: if (Tokens.together) restart(); else root.pending = false }
    function typing() { return TextKeys.typing(Window.activeFocusItem) }
    // In a text to read, clicked to select from it (Recorder's transcript): ⌘A is then all of the text, not the rows
    function reading() { const i = Window.activeFocusItem; return !!i && typeof i.cursorPosition === "number" && i.readOnly === true }

    // The shared keys that lead out of a text field, done. A text of many lines takes them itself (Tab is written, Ctrl ↑
    // moves in it), so an app that wants them from one hands it its keys here first (Chat's message field); any other key is left be
    function leaves(e) {
        const t = Tokens.token(e), id = Tokens.owner(t)
        const did = id === "stepView" || id === "panes" ? act(id, t) : t === "Esc" && (escCloses ? act("close", t) : toList())
        if (did) e.accepted = true
        return did
    }

    function pressed(e) {
        if (option) option.pressed(e)
        const t = option && option.level3(e) ? "⌥" + option.places[e.nativeScanCode] : Tokens.token(e)
        if (!t) return
        held = e.isAutoRepeat
        if (sheet && sheetTokens.indexOf(t) >= 0) { sheet.shown = !sheet.shown; e.accepted = true; return }
        if (typing() && inFieldKeys.indexOf(t) < 0) {
            // What the field left alone: the sidebar's rows from anywhere, the ways out, the sheet (Ctrl+?; ? is a letter
            // here), and in a field of one line the list beside it (↑ ↓, PgUp PgDn)
            const line = Window.activeFocusItem.lineCount === undefined, page = t === "PgUp" || t === "PgDn"
            if (sheet && (e.key === Qt.Key_Question || sheet.shown)) sheet.pressed(e)       // another key closes it
            if (e.accepted || leaves(e)) return
            if (line && (t === "↑" || t === "↓")) e.accepted = act("move", t)
            else if (line && page && ownKeys[t]) e.accepted = ownKeys[t](e) !== pass
            return
        }
        c.moved(e)
        if (sheet) {
            const shown = sheet.shown
            sheet.pressed(e)
            if (shown && sheetTakes) e.accepted = true      // the key that closes it does nothing else
            if (e.accepted) return
        }
        if (!takes(t, e)) { pending = false; return }
        const second = pending, gg = second && t === "g"
        pending = false
        if (e.isAutoRepeat && !repeats.test(t) && ownRepeating.indexOf(t) < 0) { e.accepted = true; return }
        const keys = inSidebar ? navOwnKeys : ownKeys, mine = second && keys["g" + t] || keys[t]
        if (mine && mine(e) !== pass) { e.accepted = true; return }
        if (t === "g" && !gg) { pending = true; wait.restart(); e.accepted = true; return }
        // → opens as l does; it is no key of the list, as a player or a grid has it for its own
        const id = gg ? "ends" : t === "→" ? "open" : Tokens.owner(t)
        if (id) e.accepted = act(id, gg ? "gg" : t)
    }

    // The sheet open over a text: a key there is the text's before it comes to pressed() (a letter is written, ⏎ sends in
    // Claude's field), so while it is up the text hands its keys here first, and they do as outside one (#5711). The focus
    // stays in the text, as some fields close or save as they lose it.
    // And ⌘K come as Ctrl+K (#5820): a field deletes to the line's end with it, before the Shortcut has it
    readonly property bool sheetUp: !!sheet && sheet.shown && sheetTakes
    readonly property Item covered: {
        const i = Window.activeFocusItem
        return i && typeof i.cursorPosition === "number" && (sheetUp || goCmd.enabled) ? i : null
    }
    property Item handing: null                 // the text that hands its keys over now
    property var handedTo: []                   // and whom it gave them to before
    onCoveredChanged: {
        if (handing) handing.Keys.forwardTo = handedTo
        handing = covered
        if (!handing) return
        handedTo = Array.from(handing.Keys.forwardTo)       // a copy: the list itself changes with the next line
        handing.Keys.forwardTo = [cover].concat(handedTo)
    }
    Item {
        id: cover
        Keys.onPressed: e => {
            if (!root.sheetUp) {
                e.accepted = goCmd.enabled && Tokens.token(e) === "⌘k"
                if (e.accepted && !e.isAutoRepeat) goCmd.activated()
                return
            }
            if (root.option) root.option.pressed(e)         // it follows ⌥ up and down
            root.sheet.pressed(e)
            e.accepted = true
        }
        Keys.onReleased: e => {
            if (root.sheetUp && root.option) root.option.released(e)
            e.accepted = root.sheetUp
        }
    }

    Keys.onPressed: e => pressed(e)
    Keys.onReleased: e => { if (option) option.released(e) }
    Component.onCompleted: {
        for (const id in Object.assign({}, does, navDoes)) if (!Tokens.known(id)) console.error("AppKeys: no shared key " + id)
        parent.Keys.forwardTo = [root]
        // A ListView takes ↑ ↓ itself before they come here, past the marks and the app's index
        if (view && view.keyNavigationEnabled !== undefined) view.keyNavigationEnabled = false
    }

    // The ⌘ keys as Shortcuts: a field would take Meta + a letter as text. The content is off while a panel is open over it
    // (AppPanel.behind), and they with it, but for the ids in overPanel
    property var overPanel: []
    // Ids whose ⌘ keys work in a text field now, though a field has its own (Home's ⌘Z in Claude's empty one), and keys the
    // field leaves alone that go on working from it (Forge's "⌘G", "F2")
    property var inFields: []
    readonly property var inFieldKeys: inFields.map(Tokens.norm)
    // Ids whose ⌘ keys come as the plain ones do, from where the focus is, and not as Shortcuts, which work from anywhere
    // in the window: Forge's ⌘⌫ with the model full screen over the list
    // "quit" among them is then does.quit's alone (Files' big preview, a layer over its window)
    property var asKeys: []
    // No ⌘K over another menu: left open under it, that one would act on what is in the place gone to (Files' Cut). AppGoTo's
    // own field closes it with ⌘K itself
    readonly property bool inMenu: !!Window.activeFocusItem && Window.activeFocusItem.ofMenu === true
    component Cmd: Shortcut {
        required property string does
        property bool inField: true             // in a text field too, whose own ⌘C ⌘Z these aren't
        sequences: Tokens.sequences(does)
        autoRepeat: root.ownRepeats.indexOf(does) >= 0
        // Off where the app has nothing for it: the key is then free, and an app's own Shortcut on it isn't ambiguous
        // And with the key sheet up: the key then comes to pressed(), which closes it and does nothing else
        enabled: (root.enabled || root.overPanel.indexOf(does) >= 0) && !(root.sheet && root.sheet.shown && root.sheetTakes)
                 && root.has(does) && root.asKeys.indexOf(does) < 0 && (inField || root.inFields.indexOf(does) >= 0 || !root.typing()) && !(does === "select" && root.reading())
                 && !(does === "goto" && root.inMenu)
        onActivated: {
            root.c.pointedRow = null            // as c.moved(e) does for the keys: j after ⌘A goes on from the pick
            root.act(does, sequences[0].endsWith("+A") ? "⌘a" : "")
        }
    }
    Cmd { does: "search" }
    Cmd { id: goCmd; does: "goto" }
    Cmd { does: "new" }
    Cmd { does: "newFolder" }
    Cmd { does: "claude" }
    Cmd { does: "sidebar" }
    Cmd { does: "reload" }
    Cmd { does: "settings" }
    Cmd { does: "select"; inField: false }
    Cmd { does: "delete"; inField: false }
    Cmd { does: "cut"; inField: false }
    Cmd { does: "copy"; inField: false }
    Cmd { does: "paste"; inField: false }
    Cmd { does: "undo"; inField: false }
    Shortcut { sequences: Tokens.sequences("quit"); enabled: root.asKeys.indexOf("quit") < 0; onActivated: root.act("quit", "") }

    Connections {
        target: root.search
        ignoreUnknownSignals: true
        function onReturnPressed() { root.toList(true) }
        function onDownPressed() { root.toList(true) }
        function onEscapePressed() { root.search.text = ""; root.toList() }
    }
}
