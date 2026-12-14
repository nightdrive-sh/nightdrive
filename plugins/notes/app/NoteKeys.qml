import QtQuick

// The list's keys while the keyboard isn't in the note's text (their sheet: KeyHelp.qml), the apps' shared ones
// (kit/README.md, #4097): j k move, gg ⇧G (Home End) the first and last, h ← the folders (NavSidebar's keys there),
// 1–9 the sidebar's rows, s ⇧J ⇧K ⌘A mark (Marks.qml), d m x act on the marked ones or the picked one and p moves
// what x cut here (Batch.qml), Esc lets go. press(e) does what e asks and answers whether it was one of these.
QtObject {
    id: root
    required property var win           // the window: step(), pick(), find(), newNote() …
    required property QtObject store
    required property QtObject view
    required property QtObject nav      // NavSidebar
    required property QtObject marks
    required property QtObject batch
    required property QtObject search
    required property QtObject toast
    required property QtObject movePanel
    property bool gPending: false
    readonly property Timer gTimer: Timer { interval: 800; onTriggered: root.gPending = false }

    function first() { if (store.shown.length) win.pick(store.shown[0].id) }
    function last() { if (store.shown.length) win.pick(store.shown[store.shown.length - 1].id) }

    function press(e) {
        const k = e.key, t = e.text, shift = e.modifiers & Qt.ShiftModifier
        // ⌘: Hyprland turns only some ⌘ keys into Ctrl (⌘A ⌘X ⌘V ⌘Z …, bindings.lua); the rest come as Meta
        const ctrl = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
        const enter = k === Qt.Key_Return || k === Qt.Key_Enter
        // A held ⌘⌫ trashes once: its repeats (keyd's real key, or send_shortcut's lost release) would go on down the list (#4806)
        if (ctrl && k === Qt.Key_Backspace && e.isAutoRepeat) return true
        if (gPending) {
            gPending = false; gTimer.stop()
            if (t === "g") { first(); return true }
        }
        if (ctrl) {
            if (k === Qt.Key_A) marks.all()
            else if (k === Qt.Key_X) batch.cutNotes()
            else if (k === Qt.Key_V) batch.paste()
            else if (k === Qt.Key_Backspace) batch.trash(batch.targets())
            // What the toast offers, else Claude's last change in the note shown (#5131)
            else if (k === Qt.Key_Z) return !shift && toast.act() || view.undoOutside(!!shift)
            else return false
            return true
        }
        // Marks first: ⇧J ⇧K are J K with ⇧, which would move. s marks in every app (#4244)
        if (t === "s") marks.toggle()
        else if ((k === Qt.Key_Down && shift) || t === "J") marks.markMove(1)
        else if ((k === Qt.Key_Up && shift) || t === "K") marks.markMove(-1)
        else if (k === Qt.Key_Escape && marks.count) marks.clear()
        else if (k === Qt.Key_Escape && batch.uncut()) {}
        else if (k === Qt.Key_Down || k === Qt.Key_J) win.step(1)
        else if (k === Qt.Key_Up || k === Qt.Key_K) win.step(-1)
        else if (k === Qt.Key_Home) first()
        else if (k === Qt.Key_End || t === "G") last()
        else if (t === "g") { gPending = true; gTimer.restart() }
        // h ←: the folders and tags, as f (NavSidebar: j k pick, l → ⏎ back); the frame shows where the keys went
        else if (t === "h" || k === Qt.Key_Left) { win.look.keyboard = true; win.toFolders() }
        else if (k >= Qt.Key_1 && k <= Qt.Key_9) nav.pickAt(k - Qt.Key_1)
        else if (t === "/") win.find()
        else if (t === "n") win.newNote("")
        else if (t === "r") win.renameNote()
        else if (t === "m") batch.askMove(movePanel)
        else if (t === "x") batch.cutNotes()
        else if (t === "v" || t === "p") batch.paste()     // v as ⌘V, p beside it (#4244)
        else if (t === "f") win.toFolders()
        else if (t === "d" || k === Qt.Key_Delete) batch.trash(batch.targets())
        else if (k === Qt.Key_Space) view.scroll((shift ? -1 : 1) * (view.height - 120))
        else if (k === Qt.Key_PageDown) view.scroll(view.height - 120)
        else if (k === Qt.Key_PageUp) view.scroll(-(view.height - 120))
        else if (win.onePane && win.listOpen && enter) win.listOpen = false
        else if (enter && shift) store.edit()
        else if (enter || t === "e") view.edit()
        else if (win.onePane && !win.listOpen && k === Qt.Key_Escape && store.notes.length) win.listOpen = true
        else if (k === Qt.Key_Escape && search.active) win.searchDone(true)
        else return false
        return true
    }
}
