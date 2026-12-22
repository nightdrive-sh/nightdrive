import QtQuick

// Files' keys, yazi's letters and the desktop's ⌘ keys side by side (⌘ reaches the app as Ctrl or Meta). Moving and opening
// take hjkl and the arrows alone: ⌘ + an arrow is the window manager's, and Ctrl ↑ ↓ the sidebar's row before and after. g starts a pair: gg the first row, gh home,
// gd Downloads. Space is the big preview (Quick Look's key), so marking is s, ⇧↑ ⇧↓ and Ctrl-click. press(e) does what e asks and answers whether it was one of these; the window's handler passes on the
// rest. In the sidebar (Tab, or h at a place's top) the moving keys walk its rows instead; 1–9 pick its rows.
QtObject {
    id: root
    required property var app
    property bool gPending: false
    readonly property Timer gTimer: Timer { interval: 800; onTriggered: root.gPending = false }

    function press(e) {
        const a = app, k = e.key, t = e.text
        // ⌘: Hyprland turns only some ⌘ keys into Ctrl (⌘C ⌘Z ⌘A ⌘F …, bindings.lua); the rest (⌘N ⌘L ⌘O …) come as
        // Meta, so either is ⌘ here
        const ctrl = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
        const shift = (e.modifiers & Qt.ShiftModifier) !== 0
        const alt = (e.modifiers & Qt.AltModifier) !== 0
        const enter = k === Qt.Key_Return || k === Qt.Key_Enter
        // A held ⌘⌫ trashes once: its repeats (keyd's real key, or send_shortcut's lost release) would go on down the list (#4806)
        if (ctrl && (k === Qt.Key_Backspace || k === Qt.Key_Delete) && e.isAutoRepeat) return true

        if (gPending && !ctrl) {
            gPending = false; gTimer.stop()
            if (t === "g") { a.pane === "side" ? a.sideMove(-a.places.entries.length) : a.moveTo(0); return true }
            if (t === "h") { a.go(a.home, ""); return true }
            if (t === "d") { a.goDownloads(); return true }
        }
        // Tab in the filter's field turns its scope (this folder, names below, text below); elsewhere it moves between the panes
        if ((k === Qt.Key_Tab || k === Qt.Key_Backtab) && a.filtering && a.fieldFocused) { a.toggleScope(); return true }
        if (k === Qt.Key_Tab || k === Qt.Key_Backtab) { a.switchPane(); return true }

        // 1–9: the sidebar's places (#4130); digits typed in the filter or Save's name stay theirs (their fields take them)
        if (!ctrl && !alt && t.length === 1 && t >= "1" && t <= "9") { a.pickPlace(Number(t) - 1); return true }

        // The window's own ⌘ keys (search, a new window or folder, the path, read again) work there too: the pane changes nothing of them
        const windows = ctrl && [Qt.Key_F, Qt.Key_N, Qt.Key_L, Qt.Key_R].indexOf(k) >= 0
        if (a.pane === "side" && !windows) {
            const n = a.places.entries.length
            if (k === Qt.Key_Down || t === "j") a.sideMove(1)
            else if (k === Qt.Key_Up || t === "k") a.sideMove(-1)
            else if (k === Qt.Key_Home) a.sideMove(-n)
            else if (k === Qt.Key_End || t === "G") a.sideMove(n)
            else if (t === "g") { gPending = true; gTimer.restart() }
            else if (enter || k === Qt.Key_Right || t === "l" || t === "o") a.sideOpen()
            else if (t === "/") a.startFilter()
            else if (k === Qt.Key_Escape || k === Qt.Key_Left || t === "h") a.toList()
            else return false
            return true
        }

        // The right click's menu from the keys (FileMenu), as in Mail: the picked or marked files', else the folder's
        if (k === Qt.Key_Menu || (shift && k === Qt.Key_F10)) { a.fileMenu.atCurrent(); return true }
        // ⌘C and ⌘V come as Ctrl+Insert and Shift+Insert (bindings.lua: copy and paste in every app, terminals too)
        if (k === Qt.Key_Insert && shift && !ctrl) { a.acts.paste(); return true }
        // With ⌘ (Ctrl)
        if (ctrl) {
            if (k === Qt.Key_Down || k === Qt.Key_Up) a.stepPlace(k === Qt.Key_Down ? 1 : -1)
            else if (k === Qt.Key_C || k === Qt.Key_Insert) a.acts.copy(false)
            else if (k === Qt.Key_X) a.acts.copy(true)
            else if (k === Qt.Key_V) a.acts.paste()
            else if (k === Qt.Key_O) a.openPicked(true)
            else if (k === Qt.Key_A) a.markAll()
            else if (k === Qt.Key_F) a.startFilter()
            else if (k === Qt.Key_L) a.acts.askGo()
            else if (k === Qt.Key_N && shift) a.acts.askNew(true)
            else if (k === Qt.Key_N) a.newWindow()
            else if (k === Qt.Key_P) a.printing.ask()
            else if (k === Qt.Key_R) a.reload()
            else if (k === Qt.Key_I) a.info.ask()                  // Finder's Get Info
            else if (k === Qt.Key_Backspace && shift && a.trashShown) a.acts.askEmpty()
            else if (k === Qt.Key_Backspace || k === Qt.Key_Delete) a.acts.trashPicked(true)   // ⌘⌫: at once (#4087)
            else if (k === Qt.Key_Period || k === Qt.Key_Greater) a.showHidden = !a.showHidden   // ⌘⇧. as on a Mac
            else return false
            return true
        }
        // ⌥ arrows: back and forward (⌃⌘← → arrive as these), up and open as a Mac's ⌘↑ ⌘↓
        if (alt) {
            if (k === Qt.Key_Left) a.back()
            else if (k === Qt.Key_Right) a.forward()
            else if (k === Qt.Key_Up) a.up()
            else if (k === Qt.Key_Down) a.openPicked()
            else return false
            return true
        }

        // The grid moves in two directions (FileGrid): its arrows and hjkl, and + − its thumbnails' size
        if (a.gridShown && a.grid.press(e)) return true
        if (k === Qt.Key_Down && shift) a.markMove(1)
        else if (k === Qt.Key_Up && shift) a.markMove(-1)
        else if (k === Qt.Key_Down || t === "j") a.move(1)
        else if (k === Qt.Key_Up || t === "k") a.move(-1)
        else if (k === Qt.Key_PageDown) a.move(a.page())
        else if (k === Qt.Key_PageUp) a.move(-a.page())
        else if (k === Qt.Key_Home) a.moveTo(0)
        else if (k === Qt.Key_End || t === "G") a.moveTo(a.rows.length - 1)
        else if (t === "g") { gPending = true; gTimer.restart() }
        else if (enter) a.openPicked()
        else if (k === Qt.Key_Right || t === "l") a.openPicked(false, true)   // an archive: into it, as a folder
        else if (k === Qt.Key_Left || t === "h") a.out()   // up a folder; at a place's top, to the sidebar (#4129)
        else if (k === Qt.Key_Backspace) a.up()
        else if (k === Qt.Key_Space) a.quick.toggle()
        // s selects in every Nightdrive app; v pastes, beside x c as ⌘X ⌘C ⌘V (#4244)
        else if (t === "s") a.toggleMark()
        else if (k === Qt.Key_Escape) a.letGo()
        else if (t === "c") a.acts.copy(false)       // c, x, v (p): copy, cut, paste in every Nightdrive app (#4097, #4244)
        else if (t === "x") a.acts.copy(true)
        else if (t === "v" || t === "p") a.acts.paste()
        else if (t === "d" || k === Qt.Key_Delete) a.trashShown ? a.acts.askDelete() : a.acts.trashPicked()
        else if (t === "u" && a.trashShown) a.acts.restorePicked()
        else if (t === "r" || k === Qt.Key_F2) a.acts.askRename()
        else if (t === "n" || t === "a") a.acts.askNew(false)   // n: new, as in every Nightdrive app
        else if (t === "z") a.compress.ask()        // z: zip, as c copies
        else if (t === "m") a.mailFiles.send()
        else if (t === "e") a.extractPicked()
        else if (t === "/") a.startFilter()
        else if (t === "f") a.startFilter(true)
        else if (t === "F") a.startFilter(true, true)       // the text in the files (rg), the scope after f's
        else if (t === ".") a.showHidden = !a.showHidden
        else if (t === "t") a.toggleView()
        else if (t === "T") a.acts.openTerminal()
        else if (t === "o") a.openPicked()
        else if (t === "O") a.openWith.start()          // yazi's open interactively (OpenWith)
        else if (t === "S") a.cycleSort()            // ⇧S: s selects (#4244)
        else if (t === ",") a.reversed = !a.reversed
        else if (t === "~") a.go(a.home, "")
        else if (t === "i") a.previewChoice = !a.previewShown
        else if (t === "I") a.info.ask()
        else if (t === "V") a.versions.ask()         // earlier versions, from the backup
        else if (t === "b") a.acts.toggleBookmark()
        else return false
        return true
    }
}
