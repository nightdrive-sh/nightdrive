import QtQuick

// The thread list's keys, which are most of Mail's (Mac Mail's, with j k and the rest): the list keeps the keyboard in
// every pane (Panes.qml), so this is where a key acts on the folders, the list or the open thread. Apart from
// ThreadList.qml so the list's look and its keys can each be read on their own.
QtObject {
    required property var win
    required property var ops           // Actions.qml
    required property var writer        // Writing.qml
    required property var panes
    required property var sheet
    required property var reader

    function pressed(e) {
        const k = e.key
        win.look.moved(e)              // Tab and the arrows show the keys' frame (AppPointer)
        win.option.pressed(e)          // a Mac layout's ⌥ (AppOption): ⌥F
        if (win.searcher.optionKey(e)) return
        // The list takes most keys before they reach the sheet: any but ? closes it here.
        if (win.cheats && k !== Qt.Key_Question && sheet.modifierKeys.indexOf(k) < 0) win.cheats = false
        if (panes.pressed(e)) { e.accepted = true; return }
        const ctrl = e.modifiers & Qt.ControlModifier
        const alt = e.modifiers & Qt.AltModifier
        const shift = e.modifiers & Qt.ShiftModifier
        // ⇧↑ ⇧↓ (⇧K ⇧J) pick threads from the open one on; ⌘A (Ctrl+A) picks them all, Esc none
        if (shift && (k === Qt.Key_Down || k === Qt.Key_J)) win.pickRange(win.current + 1)
        else if (shift && (k === Qt.Key_Up || k === Qt.Key_K)) win.pickRange(win.current - 1)
        else if ((ctrl || e.modifiers & Qt.MetaModifier) && k === Qt.Key_A) win.pickAll()
        else if (k === Qt.Key_Escape && win.picked.length) win.open(win.current)
        else if ((k === Qt.Key_Escape || k === Qt.Key_Left) && win.readerOpen) win.readerOpen = false
        else if (k === Qt.Key_Right && win.onePane && !win.readerOpen) win.openReader()
        else if (ctrl && k === Qt.Key_Down && win.folder < win.folders.length - 1) win.pickFolder(win.folder + 1)
        else if (ctrl && k === Qt.Key_Up && win.folder > 0) win.pickFolder(win.folder - 1)
        else if (ctrl && (k === Qt.Key_Up || k === Qt.Key_Down)) {}
        // The arrows move in the list, as in Mac Mail (Space pages through the message); with the thread
        // alone on show they scroll it, and j k or ⌥ arrows move on. Only the list on show: PgUp PgDn too
        // Files' v: mark and go on; j k then move among the marks without dropping them (shell.qml, markNext)
        else if (k === Qt.Key_V && !ctrl && !(win.onePane && win.readerOpen)) win.markNext()
        else if (win.marking && (k === Qt.Key_Down || k === Qt.Key_J)) win.moveMarking(win.current + 1)
        else if (win.marking && (k === Qt.Key_Up || k === Qt.Key_K)) win.moveMarking(win.current - 1)
        else if (win.listOnly && (k === Qt.Key_Down || k === Qt.Key_J)) win.open(Math.min(win.current + 1, win.threads.length - 1))
        else if (win.listOnly && (k === Qt.Key_Up || k === Qt.Key_K)) win.open(Math.max(win.current - 1, 0))
        else if (win.listOnly && k === Qt.Key_PageDown) win.open(Math.min(win.current + 10, win.threads.length - 1))
        else if (win.listOnly && k === Qt.Key_PageUp) win.open(Math.max(win.current - 10, 0))
        else if ((k === Qt.Key_J || (alt || !win.readerOpen) && k === Qt.Key_Down) && win.current < win.threads.length - 1) win.open(win.current + 1)
        else if ((k === Qt.Key_K || (alt || !win.readerOpen) && k === Qt.Key_Up) && win.current > 0) win.open(win.current - 1)
        else if ((alt || !win.readerOpen) && (k === Qt.Key_Up || k === Qt.Key_Down)) {}
        else if (k === Qt.Key_Down) win.scrollMessage(win.arrowStep)
        else if (k === Qt.Key_Up) win.scrollMessage(-win.arrowStep)
        else if (k === Qt.Key_Question) win.cheats = !win.cheats
        // t: the message as HTML or text (⇧H in the browser); h is left for the sidebar, as in the other apps (#4097)
        else if (k === Qt.Key_H && shift) win.openBrowser()
        else if (k === Qt.Key_T && !ctrl) win.htmlMode = (win.htmlMode + 1) % 3
        // ⌘C copies the text selected in the message (Thread.copy), and never starts a new message
        else if (reader.isCopy(e)) reader.copy()
        // n and ⌘N: c copies in every app (#4097), so it no longer starts a message
        else if (k === Qt.Key_N && !ctrl) win.compose("new")
        else if (k === Qt.Key_F) win.compose("forward")
        // Enter opens the thread in a window of its own; in one pane, first in the window. o and l (Files' open) too.
        else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_O || k === Qt.Key_L) { if (writer.draft()) win.compose("resume"); else if (win.onePane && !win.readerOpen) win.openReader(); else win.openWindow(win.current) }
        // r answers everyone, ⇧R only the sender; ⌘⇧C (Ctrl+Shift+C) has Claude write the reply.
        else if (k === Qt.Key_R && !alt) win.compose(e.modifiers & Qt.ShiftModifier ? "reply" : "all")
        else if (k === Qt.Key_A || k === Qt.Key_E) ops.archive()
        else if ((k === Qt.Key_Backspace || k === Qt.Key_Delete) && shift && (ctrl || e.modifiers & Qt.MetaModifier)) ops.emptyFolder()
        else if (k === Qt.Key_D || k === Qt.Key_NumberSign || k === Qt.Key_Backspace || k === Qt.Key_Delete) ops.trash()
        else if (k === Qt.Key_Exclam) ops.spam()
        else if (k === Qt.Key_U && shift) ops.markAllRead(win.folder, true)
        else if (k === Qt.Key_U) ops.toggleRead()
        else if (k === Qt.Key_M && !ctrl) win.menus.moveMenu()      // your own folders (SortMenus.qml)
        else if (k >= Qt.Key_1 && k < Qt.Key_1 + win.folders.length) win.pickFolder(k - Qt.Key_1)
        else if (k === Qt.Key_PageDown || k === Qt.Key_PageUp) win.scrollMessage((k === Qt.Key_PageUp ? -1 : 1) * (reader.height - 80))
        else if (k === Qt.Key_Space) win.scrollMessage((e.modifiers & Qt.ShiftModifier ? -1 : 1) * (reader.height - 80))
        else return
        e.accepted = true
    }
}
