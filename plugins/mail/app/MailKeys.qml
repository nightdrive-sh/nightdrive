import QtQuick
import qs.kit

// Mail's keys: the shared ones from the kit's AppKeys (#5690), here only what they do, and Mail's own (Mac Mail's, #4097).
// The list keeps the focus for the folders and the open thread too: focus in the thread's text stopped the window's keys
// (Thread.qml), so `pane` says which of the list and the folders they act on. Tab, h and ← go to the folders, where ↑ ↓ pick
// one and l, o, →, ⏎, Esc go back (#4129); there nothing acts on the message open beside them (d trashed it, #5667).
AppKeys {
    id: root
    required property var win
    required property var ops           // Actions.qml
    required property var writer        // Writing.qml
    required property var reader        // the open Thread
    required property var claude        // MailClaude.qml
    readonly property var cut: win.cuts
    readonly property var pick: reader.pick     // the message or note the keys are on in the thread (ThreadPick.qml, #5670)

    // The folders hide in a narrow window, and the keys go back to the list with them
    property string pane: "list"
    readonly property string at: pane === "folders" && win.showFolders ? "folders" : "list"
    // Whether the keys are the list's: not from a field, or from a card of Claude's (d there would trash)
    readonly property bool here: list.activeFocus
    // and it is in sight: under Claude alone on show only the way out works, and ⏎ into its field
    readonly property bool onList: here && !win.covered
    // In one pane the thread shows in the list's place
    readonly property bool alone: win.onePane && win.readerOpen

    app: "mail"
    marks: false                            // the threads picked are the window's own (win.picked)
    sheetTakes: false                       // with the sheet up a key does its own thing too
    option: win.option
    overPanel: ["new", "newFolder", "undo", "reload", "settings", "sidebar"]
    takes: t => onList || here && (t === "⏎" || t === "Esc")
    inSidebar: onList && at === "folders"
    navCount: onList ? win.folders.length : 0
    navIndex: win.folder
    onNavPicked: i => win.pickFolder(i, true)
    // s marks on down the list, and what moves goes on
    ownRepeats: ["s", "w", "b", "⇧j", "⇧k", "⌥↑", "⌥↓"]

    // ⌘ + a key is a Shortcut, which leaves the key sheet up: it would cover the question a delete asks
    function quiet() { if (sheet.shown) sheet.shown = false }
    function toFolders() { if (win.showFolders) { pane = "folders"; win.look.keyboard = true } else pane = "list" }
    function toRows() { pane = "list" }

    readonly property var both: ({
        "new": () => win.compose("new"),
        newFolder: () => { if (!win.needsAccount) win.menus.newFolder() },
        undo: () => ops.undo(),
        search: () => { win.roomForLists(); win.search.forceActiveFocus() },
        // Fetches new mail now (`nightmail sync`, which shows it once indexed), as Mac Mail's Get New Mail
        reload: () => { win.reload(true); win.mailer.nightmail(["sync"]) },
        settings: () => win.showSettings = !win.showSettings,
        sidebar: () => { const on = !win.showFolders; win.roomForLists(); win.foldersChoice = on },
        claude: () => { if (!win.needsAccount) claude.turn(win.claudeShown, on => win.showClaude(on)) },
        quit: () => writer.quit(false)
    })
    readonly property var underClaude: ({ open: () => win.claudeKeys(), close: () => win.showClaude(false) })
    // In the list and beside the folders alike. A folder picked by its number is gone to: the keys are the list's then
    readonly property var folderDoes: ({
        views: i => { if (i < win.folders.length) win.pickFolder(i) },
        ends: last => goTo(last),
        copy: () => copyIds(),
        paste: () => { quiet(); cut.paste() }
    })
    readonly property var listDoes: Object.assign({
        // j k and the arrows; while marking they keep the marks (win.markNext)
        move: d => { if (win.marking) win.moveMarking(win.current + d); else go(d) },
        open: (row, i, t) => {
            if (t === "→") { if (!win.onePane || win.readerOpen) return pass; win.openReader() }
            else if (t === "⏎" && onNote()) pick.write(pick.message, pick.note)
            // In a window of its own; in one pane, first in the window
            else writer.enter(() => { if (win.onePane && !win.readerOpen) win.openReader(); else win.openWindow(win.current) })
        },
        back: () => { if (win.readerOpen) win.readerOpen = false; else if (win.showFolders) toFolders(); else return pass },
        panes: () => toFolders(),
        close: () => {
            if (onThread() && pick.message !== "") pick.clear()
            else if (win.picked.length) win.open(win.current)
            else if (win.readerOpen) win.readerOpen = false
            else if (cut.threads.length) { cut.clear(); win.say("") }
            else return pass
        },
        select: t => {
            if (t === "⌘a") { quiet(); win.pickAll() }
            else if (t !== "s") win.pickRange(win.current + (t === "⇧↑" ? -1 : 1))
            else if (alone) return pass
            else win.markNext()
        },
        "delete": () => { quiet(); if (onNote()) pick.remove(pick.note); else ops.trash() },
        cut: () => { quiet(); cut.take() }
    }, folderDoes)
    does: Object.assign({}, both, onList ? listDoes : here ? underClaude : {})
    navDoes: Object.assign({
        open: () => toRows(), back: () => toRows(), panes: () => toRows(), close: () => toRows(),
        // One of your own folders, after asking (SortMenus.qml), as its menu does
        "delete": () => { quiet(); if (ownFolder()) win.menus.askDelete(win.folder) },
        rename: (i, t) => { if (t === "F2" && ownFolder()) win.menus.askRename(i) }
    }, both, folderDoes)

    // Beside the folders too: how the open thread shows, and what is the folder's
    readonly property var bothOwn: ({
        t: () => html(), "⇧T": () => html(),
        "⇧H": () => win.openBrowser(),
        ".": () => reader.toggleQuotes(),               // the quoted history, an Outlook reply's earlier messages (#5359)
        "⇧U": () => ops.markAllRead(win.folder, true),
        "⇧N": () => win.compose("new"),
        "⌥F": () => win.searcher.on ? win.searcher.toggle() : pass,     // with a Mac layout's ⌥; Alt+F is the window's
        Space: () => page(1), "⇧Space": () => page(-1),
        PgDn: () => listPage(1), PgUp: () => listPage(-1),
        "Ctrl Tab": () => account(1), "Ctrl ⇧Tab": () => account(-1)
    })
    navOwn: Object.assign({
        "⌥↑": () => act("move", "↑"), "⌥↓": () => act("move", "↓"), "⇧K": () => act("move", "↑"), "⇧J": () => act("move", "↓"),
        "⇧⏎": () => toRows(),
        "⌫": () => act("delete", "⌫"), "⇧⌫": () => act("delete", "⌫"), "⇧Del": () => act("delete", "Del"), "Ctrl Del": () => act("delete", "Del"),
        "⌘⇧⌫": () => ownFolder() ? act("delete", "") : ops.emptyFolder(),
        "⌘⇧Del": () => ownFolder() ? act("delete", "") : ops.emptyFolder()
    }, bothOwn, digits)
    readonly property var listOwn: ({
        // With the thread alone on show they scroll it, and j k or ⌥ arrows move on, as in Mac Mail
        "↑": () => scroll(-1), "↓": () => scroll(1),
        "⌥↑": () => act("move", "↑"), "⌥↓": () => act("move", "↓"),
        "⇧J": () => act("select", "⇧↓"), "⇧K": () => act("select", "⇧↑"),
        a: () => ops.archive(), e: () => ops.archive(),
        r: () => win.compose("all"), "⇧R": () => win.compose("reply"), f: () => win.compose("forward"),
        u: () => ops.toggleRead(),
        m: () => win.menus.moveMenu(),                  // your own folders (SortMenus.qml)
        "!": () => ops.spam(), "#": () => ops.trash(),
        "⌫": () => act("delete", "⌫"), "Ctrl Del": () => act("delete", "Del"),
        "⌘⇧⌫": () => ops.emptyFolder(), "⌘⇧Del": () => ops.emptyFolder(),
        Menu: () => win.threadMenu.atCurrent(), "⇧F10": () => win.threadMenu.atCurrent(),      // the right click's (RowMenu.qml)
        // The thread's messages and notes. Just after j they are still the last thread's: i waits for its own
        w: () => onThread() ? pick.step(1) : pass, b: () => onThread() ? pick.step(-1) : pass,
        i: () => { if (win.picked.length) return pass; if (win.threadShown()) pick.write(); else win.writeNote() }
    })
    // With ⇧ these do the same
    readonly property var shifted: {
        const out = {}
        for (const t of ["a", "e", "f", "m", "⌫"]) out["⇧" + t] = listOwn[t]
        for (const [id, keys] of [["delete", "d Del"], ["select", "s"], ["open", "o ⏎"]])
            for (const t of keys.split(" ")) out["⇧" + t] = () => act(id, t)
        return out
    }
    // Ctrl 1 … 9 as 1 … 9
    readonly property var digits: {
        const out = {}
        for (let i = 1; i <= 9; i++) out["Ctrl " + i] = () => act("views", String(i))
        return out
    }
    own: onList ? Object.assign({}, bothOwn, digits, listOwn, shifted) : ({})

    // ⌘C and ⌘V come as Ctrl+Insert and Shift+Insert (hypr/bindings.lua: copy and paste in every app); Ctrl+C and Ctrl+V
    // as themselves are the kit's
    Shortcut { sequences: ["Ctrl+Ins"]; enabled: root.enabled && root.onList; onActivated: root.act("copy", "") }
    // The search from Claude's cards too, which take every key of theirs, and from under Claude
    Shortcut { sequences: ["/"]; enabled: root.enabled && !root.onList; onActivated: root.act("search", "/") }
    Shortcut { sequences: ["Shift+Ins"]; enabled: root.enabled && root.onList; onActivated: root.act("paste", "") }

    function ownFolder() { return !!win.folders[win.folder].own }
    // The messages on show are the thread's the list is on, and it alone is picked
    function onThread() { return !win.picked.length && win.threadShown() }
    function onNote() { return onThread() && pick.note !== "" }
    function html() { win.htmlMode = (win.htmlMode + 1) % 3 }
    function account(d) { const n = win.accounts.length; if (n > 1) win.pickAccount((win.acct + d + n) % n, true) }

    // The thread the pointer last moved onto, else on from the open one (AppLook.stepFrom, #4155)
    function go(d) {
        if (!win.threads.length) return
        const i = clamp(win.look.stepFrom(win.list, win.current, d), win.threads.length)
        if (i !== win.current) win.open(i)
    }
    function scroll(d) { if (!win.readerOpen || win.marking) return pass; win.scrollMessage(d * win.arrowStep) }
    function page(d) { win.scrollMessage(d * (reader.height - 80)) }
    // Only the list on show: a page in it
    function listPage(d) { if (win.listOnly) win.open(clamp(win.current + 10 * d, win.threads.length)); else page(d) }
    // The first or last row of what the keys are on: the folders, the list (keeping marks while marking), or with the
    // thread alone on show the top or the foot of the thread
    function goTo(last) {
        if (inSidebar) win.pickFolder(last ? win.folders.length - 1 : 0, true)
        else if (alone) win.scrollMessage(last ? reader.contentHeight : -reader.contentHeight)
        else {
            const i = last ? win.threads.length - 1 : 0
            if (win.marking) win.moveMarking(i)
            else if (i >= 0 && i !== win.current) win.open(i)
        }
    }
    // The text selected in the message; with none, the threads' lines, as the right-click menu's Copy Message ID (#4296)
    function copyIds() {
        quiet()
        if (reader.selecting && reader.selecting.selectedText) reader.copy()
        else if (win.targets().length) win.threadMenu.copy(win.targets())
    }
}
