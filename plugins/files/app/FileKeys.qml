import QtQuick
import qs.kit

// Files' keys: the shared ones from the kit's AppKeys (#5688), here what they do, with yazi's letters and the desktop's ⌘
// keys as Files' own beside them. The list keeps the focus for the sidebar too: the window's pane says which of the two the
// keys act on (Tab, or h at a place's top). The grid moves in two directions (FileGrid's step). The big preview
// has its own (QuickLook), and so have the panels.
AppKeys {
    id: root
    required property var win              // FilesWindow

    app: "files"
    sheetTakes: false                      // with the sheet up a key does its own thing too
    marks: false                           // Files keeps its own, by path (FilesWindow): what select does is said below
    view: win.view
    count: win.rows.length
    index: win.current
    onPicked: i => win.moveTo(i)
    nameAt: i => win.rows[i].name          // ⌥ + a letter
    inSidebar: win.pane === "side"
    navCount: win.places.entries.length
    navIndex: win.sideIndex
    onNavPicked: i => win.sideIndex = i

    // These ⌘ keys act where the keys are, as d and c do: Claude's field and the panels keep theirs. The others work from
    // the whole window, and those in overPanel over a panel too
    asKeys: ["search", "new", "newFolder", "reload", "select", "delete", "cut", "copy", "paste"]
    overPanel: ["undo", "sidebar", "settings"]
    // The filter's field leaves these alone: they are the list's while one types. Esc, ⏎ and ↓ are the field's (PathHeader),
    // and ← → once the cursor is at that end of the text
    inFields: ["undo", "←", "→", "⇧←", "⇧→", "↑", "⇧↑", "PgUp", "PgDn", "F2", "Menu", "⇧F10", "⌥↑", "⌥↓", "⌘F", "⌘N", "⌘⇧N", "⌘R", "⌘L", "⌘O", "⌘P", "⌘I", "⌘.", "⌘⇧.", "⌘⇧>"]
    ownRepeats: ["undo", "s", "h", "l", "⌫", "+", "=", "-", "⌥←", "⌥→", "⌥↑", "⌥↓"]

    // In either pane
    readonly property var both: ({
        views: i => win.pickPlace(i),
        search: () => win.startFilter(),
        newFolder: () => win.acts.askNew(true),
        reload: () => win.reload(),
        undo: () => win.undo(),
        claude: () => win.turnClaude(),
        sidebar: () => win.sidebarChoice = !win.sidebarShown,
        settings: () => { if (win.showSettings) win.showSettings = false; else win.openSettings() },
        quit: () => win.manager.quit(true)
    })
    does: Object.assign({
        move: d => win.gridShown ? win.grid.step(d * win.grid.columns, false, true) : pass,
        select: t => {
            const d = t === "⇧↑" ? -1 : 1
            if (t === "⌘a") win.markAll()
            else if (t === "s") win.toggleMark()
            else if (win.gridShown) win.grid.step(d * win.grid.columns, true, true)
            else win.markMove(d)
        },
        // → and l go into an archive as into a folder; ⏎ and o extract it
        // In a picker's window ⏎ with no row picked saves (PickBar)
        open: (row, i, t) => { if (t !== "⏎" || !win.pickBar.enter()) win.openPicked(false, t === "→" || t === "l") },
        back: () => win.out(),             // up a folder; at a place's top, to the sidebar (#4129)
        panes: () => turn(),
        stepView: d => win.stepPlace(d),
        close: () => win.letGo(),
        "new": () => win.acts.askNew(false),
        rename: () => win.acts.askRename(),
        // ⌘⌫ at once (#4087), d and Del after asking
        "delete": (rows, t) => t === "⌘⌫" ? win.acts.trashPicked(true) : win.trashShown ? win.acts.askDelete() : win.acts.trashPicked(),
        copy: () => win.acts.copy(false),
        cut: () => win.acts.copy(true),
        paste: () => win.acts.paste()
    }, both)
    navDoes: Object.assign({
        open: () => win.sideOpen(),
        back: () => win.toList(), close: () => win.toList(),
        panes: () => turn(),               // a click in the field leaves the pane the sidebar
        stepView: d => stepNav(d),
        "new": () => pass                  // n makes a file in the list only
    }, both)

    // ⌘N isn't the list's new file, and it and ⌘L work in the sidebar too
    readonly property var bothOwn: ({
        "⌘N": () => win.newWindow(),
        "⌘L": () => win.acts.askGo(),
        gh: () => win.go(win.home, ""),
        gd: () => win.goDownloads()
    })
    navOwn: Object.assign({ "⌘O": () => win.sideOpen() }, bothOwn)
    own: Object.assign({
        // Back and forward (⌃⌘← → come as these), up, and open as a Mac's ⌘↓
        "⌥←": () => win.back(), "⌥→": () => win.forward(), "⌥↑": () => win.up(), "⌥↓": () => win.openPicked(),
        "⌫": () => win.up(),
        "~": () => win.go(win.home, ""),
        PgDn: () => win.move(win.page()), PgUp: () => win.move(-win.page()),
        Space: () => win.quick.toggle(),
        f: () => win.startFilter(true),
        "⇧F": () => win.startFilter(true, true),       // the text in the files (rg), the scope after f's
        a: () => win.acts.askNew(false),
        z: () => win.compress.ask(),
        m: () => win.mailFiles.send(),
        e: () => win.extractPicked(),
        u: () => win.trashShown ? win.acts.restorePicked() : pass,
        t: () => win.toggleView(),
        "⇧T": () => win.acts.openTerminal(),
        "⇧O": () => win.openWith.start(),              // yazi's open interactively (OpenWith)
        "⇧S": () => win.cycleSort(),
        ",": () => win.reversed = !win.reversed,
        i: () => win.previewChoice = !win.previewShown,
        "⇧I": () => win.info.ask(), "⌘I": () => win.info.ask(),        // Finder's Get Info
        "⇧V": () => win.versions.ask(),
        b: () => win.acts.toggleBookmark(),
        "⌘O": () => win.openPicked(true),
        "⌘P": () => win.printing.ask(),
        // ⌘⇧. as on a Mac, with the sign ⇧ makes of it too
        ".": () => hidden(), "⌘.": () => hidden(), "⌘⇧.": () => hidden(), "⌘⇧>": () => hidden(),
        "⌘Del": () => win.acts.trashPicked(true),
        "⌘⇧⌫": () => win.trashShown ? win.acts.askEmpty() : win.acts.trashPicked(true),
        "⌘⇧C": () => win.acts.copy(false), "⌘⇧V": () => win.acts.paste(),       // a terminal's habit
        // The right click's menu: the picked or marked files', else the folder's (FileMenu)
        Menu: () => win.fileMenu.atCurrent(), "⇧F10": () => win.fileMenu.atCurrent()
    }, bothOwn, win.gridShown ? gridOwn : {})
    // In the filter's field Tab turns its scope: this folder, names below, text below
    function turn() { if (win.fieldFocused) win.toggleScope(); else win.switchPane() }
    function hidden() { win.showHidden = !win.showHidden }

    // h ← at a line's first tile are back's, as in the list
    readonly property var gridOwn: ({
        h: () => win.grid.atLineStart ? pass : win.grid.step(-1), "←": () => win.grid.atLineStart ? pass : win.grid.step(-1),
        l: () => win.grid.step(1), "→": () => win.grid.step(1),
        "⇧←": () => win.grid.step(-1, true), "⇧→": () => win.grid.step(1, true),
        "+": () => win.tileStep(1), "=": () => win.tileStep(1), "-": () => win.tileStep(-1)       // = is + without ⇧ on a US keyboard
    })
}
