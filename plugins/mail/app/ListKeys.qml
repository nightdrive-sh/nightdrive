import QtQuick

// The thread list's keys, which are most of Mail's (Mac Mail's, with j k and the rest): the list keeps the keyboard in
// every pane (Panes.qml), so this is where a key acts on the folders, the list or the open thread. Apart from
// ThreadList.qml so the list's look and its keys can each be read on their own.
QtObject {
    id: root
    required property var win
    required property var ops           // Actions.qml
    required property var writer        // Writing.qml
    required property var panes
    required property var sheet
    required property var reader
    required property var cut           // Cut.qml: x and p

    // gg: the first g waits a moment for the second, as in Tasks (#4131)
    property bool gPending: false
    readonly property Timer gTimer: Timer { interval: 800; onTriggered: root.gPending = false }
    // gg Home: 0, ⇧G End: 1, else -1. By the text, as Tasks: G is ⇧G whatever sent it
    function edge(e, k, plain) {
        const t = e.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier) ? "" : e.text
        if (gPending) { gPending = false; gTimer.stop(); if (t === "g") return 0 }
        if (k === Qt.Key_Home && plain) return 0
        if (k === Qt.Key_End && plain || t === "G") return 1
        if (t === "g") { gPending = true; gTimer.restart() }
        return -1
    }
    // The first or last row of what the keys are on: the folders, the list (keeping marks while marking), or with the
    // thread alone on show (one pane) the top or the foot of the thread
    function goTo(last) {
        if (panes.at === "folders") win.pickFolder(last ? win.folders.length - 1 : 0, true)
        else if (win.onePane && win.readerOpen) win.scrollMessage(last ? reader.contentHeight : -reader.contentHeight)
        else {
            const i = last ? win.threads.length - 1 : 0
            if (win.marking) win.moveMarking(i)
            else if (i >= 0 && i !== win.current) win.open(i)
        }
    }

    // ↓ ↑ j k: the thread the pointer last moved onto, else on from the open one (AppLook.stepFrom, #4155)
    function step(d) {
        if (!win.threads.length) return
        const i = Math.max(0, Math.min(win.look.stepFrom(win.list, win.current, d), win.threads.length - 1))
        if (i !== win.current) win.open(i)
    }

    // The thread's own keys, while it is the one the list is on: just after j its messages are still the last one's
    function notes(e, k, plain) {
        if (win.picked.length) return false
        if (win.threadShown()) return reader.pick.pressed(e)
        if (plain && k === Qt.Key_I) { win.writeNote(); return true }
        return false
    }

    function pressed(e) {
        const k = e.key
        // ⌘J is the window's (Claude, #5133): never a plain j here
        if (k === Qt.Key_J && e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) { e.accepted = false; return }
        // Claude alone on show: the list and the thread are out of sight, so no key may reach them (d would trash)
        if (win.covered) {
            if (k === Qt.Key_Escape) win.showClaude(false)
            else if (k === Qt.Key_Return || k === Qt.Key_Enter) win.claudeKeys()
            e.accepted = !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))
            return
        }
        win.look.moved(e)              // Tab and the arrows show the keys' frame (AppPointer)
        win.option.pressed(e)          // a Mac layout's ⌥ (AppOption): ⌥F
        if (win.searcher.optionKey(e)) return
        // The list takes most keys before they reach the sheet: any but ? closes it here.
        if (win.cheats && k !== Qt.Key_Question && sheet.modifierKeys.indexOf(k) < 0) win.cheats = false
        const ctrl = e.modifiers & Qt.ControlModifier
        const alt = e.modifiers & Qt.AltModifier
        const shift = e.modifiers & Qt.ShiftModifier
        const plain = !(ctrl || alt || shift || e.modifiers & Qt.MetaModifier)
        // A held ⌘⌫ trashes once: its repeats (keyd's real key, or send_shortcut's lost release) would go on down the list (#4806)
        if ((ctrl || e.modifiers & Qt.MetaModifier) && k === Qt.Key_Backspace && e.isAutoRepeat) { e.accepted = true; return }
        // ⌘X ⌘V as x v (#5667); ⌘V comes as Shift+Insert (hypr/bindings.lua)
        const cmd = (ctrl || e.modifiers & Qt.MetaModifier) && !alt && !shift
        if (cmd && k === Qt.Key_X) { if (panes.at === "list") cut.take(); e.accepted = true; return }
        if (cmd && k === Qt.Key_V || shift && !ctrl && k === Qt.Key_Insert) { cut.paste(); e.accepted = true; return }
        // A letter with ⌘ or Ctrl held isn't the bare letter's: ⌘E archived, ⌘U marked unread. ⌘A and ⌘C are taken below
        if ((ctrl || e.modifiers & Qt.MetaModifier) && k >= Qt.Key_A && k <= Qt.Key_Z && k !== Qt.Key_A && !reader.isCopy(e)) return
        // Before the folders' keys, as gg ⇧G Home End go to the first and last folder there
        const to = edge(e, k, plain)
        if (to >= 0) { goTo(to); e.accepted = true; return }
        if (gPending) { e.accepted = true; return }
        // w b i, and ⏎ d Esc on a note picked in the open thread (ThreadPick.qml, #5670)
        if (panes.at === "list" && notes(e, k, plain)) { e.accepted = true; return }
        if (panes.pressed(e)) { e.accepted = true; return }
        // ⇧↑ ⇧↓ (⇧K ⇧J) pick threads from the open one on; ⌘A (Ctrl+A) picks them all, Esc none
        if (shift && (k === Qt.Key_Down || k === Qt.Key_J)) win.pickRange(win.current + 1)
        else if (shift && (k === Qt.Key_Up || k === Qt.Key_K)) win.pickRange(win.current - 1)
        else if ((ctrl || e.modifiers & Qt.MetaModifier) && k === Qt.Key_A) win.pickAll()
        else if (k === Qt.Key_Escape && win.picked.length) win.open(win.current)
        else if ((k === Qt.Key_Escape || k === Qt.Key_Left || plain && k === Qt.Key_H) && win.readerOpen) win.readerOpen = false
        // Esc lets a cut go once it has nothing else to close (Cut.qml)
        else if (k === Qt.Key_Escape && cut.threads.length) { cut.clear(); win.say("") }
        else if (k === Qt.Key_Right && win.onePane && !win.readerOpen) win.openReader()
        else if (ctrl && k === Qt.Key_Down && win.folder < win.folders.length - 1) win.pickFolder(win.folder + 1)
        else if (ctrl && k === Qt.Key_Up && win.folder > 0) win.pickFolder(win.folder - 1)
        else if (ctrl && (k === Qt.Key_Up || k === Qt.Key_Down)) {}
        // The arrows move in the list, as in Mac Mail (Space pages through the message); with the thread
        // alone on show they scroll it, and j k or ⌥ arrows move on. Only the list on show: PgUp PgDn too
        // Files' s (#4244): mark and go on; j k then move among the marks without dropping them (shell.qml, markNext)
        else if (k === Qt.Key_S && !ctrl && !(win.onePane && win.readerOpen)) win.markNext()
        else if (win.marking && (k === Qt.Key_Down || k === Qt.Key_J)) win.moveMarking(win.current + 1)
        else if (win.marking && (k === Qt.Key_Up || k === Qt.Key_K)) win.moveMarking(win.current - 1)
        else if (win.listOnly && (k === Qt.Key_Down || k === Qt.Key_J)) step(1)
        else if (win.listOnly && (k === Qt.Key_Up || k === Qt.Key_K)) step(-1)
        else if (win.listOnly && k === Qt.Key_PageDown) win.open(Math.min(win.current + 10, win.threads.length - 1))
        else if (win.listOnly && k === Qt.Key_PageUp) win.open(Math.max(win.current - 10, 0))
        else if (k === Qt.Key_J || (alt || !win.readerOpen) && k === Qt.Key_Down) step(1)
        else if (k === Qt.Key_K || (alt || !win.readerOpen) && k === Qt.Key_Up) step(-1)
        else if ((alt || !win.readerOpen) && (k === Qt.Key_Up || k === Qt.Key_Down)) {}
        else if (k === Qt.Key_Down) win.scrollMessage(win.arrowStep)
        else if (k === Qt.Key_Up) win.scrollMessage(-win.arrowStep)
        else if (k === Qt.Key_Question) win.cheats = !win.cheats
        // t: the message as HTML or text (⇧H in the browser); h is left for the sidebar, as in the other apps (#4097)
        else if (k === Qt.Key_H && shift) win.openBrowser()
        else if (k === Qt.Key_T && !ctrl) win.htmlMode = (win.htmlMode + 1) % 3
        // .: the open thread's quoted history (an Outlook reply's earlier messages) shown or folded again (#5359)
        else if (k === Qt.Key_Period && !ctrl) reader.toggleQuotes()
        // ⌘C copies the text selected in the message (Thread.copy), and never starts a new message; with none selected,
        // the threads' lines, as the right-click menu's Copy Message ID (RowMenu.qml, #4296)
        else if (reader.isCopy(e) || plain && k === Qt.Key_C) { if (reader.selecting && reader.selecting.selectedText) reader.copy(); else if (win.targets().length) win.threadMenu.copy(win.targets()) }
        // n and ⌘N: c copies, as in every app (#4097)
        else if (k === Qt.Key_N && !ctrl) win.compose("new")
        else if (k === Qt.Key_F) win.compose("forward")
        // Enter opens the thread in a window of its own; in one pane, first in the window. o and l (Files' open) too.
        else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_O || k === Qt.Key_L) writer.enter(() => { if (win.onePane && !win.readerOpen) win.openReader(); else win.openWindow(win.current) })
        // r answers everyone, ⇧R only the sender; ⌘⇧C (Ctrl+Shift+C) has Claude write the reply.
        else if (k === Qt.Key_R && !alt) win.compose(e.modifiers & Qt.ShiftModifier ? "reply" : "all")
        else if (k === Qt.Key_A || k === Qt.Key_E) ops.archive()
        else if ((k === Qt.Key_Backspace || k === Qt.Key_Delete) && shift && (ctrl || e.modifiers & Qt.MetaModifier)) ops.emptyFolder()
        else if (k === Qt.Key_D || k === Qt.Key_NumberSign || k === Qt.Key_Backspace || k === Qt.Key_Delete) ops.trash()
        else if (k === Qt.Key_Exclam) ops.spam()
        else if (k === Qt.Key_U && shift) ops.markAllRead(win.folder, true)
        else if (k === Qt.Key_U) ops.toggleRead()
        else if (k === Qt.Key_M && !ctrl) win.menus.moveMenu()      // your own folders (SortMenus.qml)
        else if (k === Qt.Key_Menu || shift && k === Qt.Key_F10) win.threadMenu.atCurrent()   // the right click's menu (RowMenu.qml)
        // x cuts the thread (or the picked ones), p moves them into the folder on show, as m and a drag do (#4126)
        else if (k === Qt.Key_X && plain) cut.take()
        else if ((k === Qt.Key_V || k === Qt.Key_P) && plain) cut.paste()     // v as ⌘V, p beside it (#4244)
        else if (k >= Qt.Key_1 && k < Qt.Key_1 + win.folders.length) win.pickFolder(k - Qt.Key_1)
        else if (k === Qt.Key_PageDown || k === Qt.Key_PageUp) win.scrollMessage((k === Qt.Key_PageUp ? -1 : 1) * (reader.height - 80))
        else if (k === Qt.Key_Space) win.scrollMessage((e.modifiers & Qt.ShiftModifier ? -1 : 1) * (reader.height - 80))
        else return
        e.accepted = true
    }
}
