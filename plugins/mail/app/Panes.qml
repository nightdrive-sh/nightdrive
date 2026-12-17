import QtQuick

// Tab and ⇧Tab move the keyboard to the folders and back to the list (as Garage's Tab goes to its snapshots and back);
// Ctrl+Tab and Ctrl+⇧Tab show the next and previous account's folders.
// The list keeps the keys in both: focus in the thread's text stopped the window's keys (Thread.qml), so `pane` only
// says which part they act on. h and ← go there from the list too, as in Tasks and the other apps (#4129). In the
// folders ↑ ↓ (j k) pick a folder, l, →, Enter or Esc go back to the list, and every other key works as it does there.
QtObject {
    id: root
    required property var win
    property string pane: "list"
    // The folders hide in a narrow window, and the keys go back to the list with them
    readonly property string at: pane === "folders" && win.showFolders ? "folders" : "list"

    // From the list's key handler, before its own keys: true when the key was Tab's or the folders'
    function pressed(e) {
        const k = e.key, ctrl = e.modifiers & Qt.ControlModifier, n = win.accounts.length
        const plain = !(e.modifiers & (Qt.ControlModifier | Qt.ShiftModifier | Qt.AltModifier | Qt.MetaModifier))
        const back = plain && (k === Qt.Key_H || k === Qt.Key_Left)
        if (ctrl && (k === Qt.Key_Tab || k === Qt.Key_Backtab)) {
            if (n > 1) win.pickAccount((win.acct + (k === Qt.Key_Tab ? 1 : n - 1)) % n, true)
        }
        else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) pane = at === "list" && win.showFolders ? "folders" : "list"
        // h ←: from the list to the folders, when they show; the thread alone on show (one pane) goes back first (ListKeys)
        // (the look's frame shows the keys' place: the kit's AppLook.moved knows ← but not h)
        else if (back && at === "list" && win.showFolders && !(win.onePane && win.readerOpen)) { pane = "folders"; win.look.keyboard = true }
        else if (at !== "folders") return false
        else if (k === Qt.Key_Down || k === Qt.Key_J) { if (win.folder < win.folders.length - 1) win.pickFolder(win.folder + 1, true) }
        else if (k === Qt.Key_Up || k === Qt.Key_K) { if (win.folder > 0) win.pickFolder(win.folder - 1, true) }
        else if (k === Qt.Key_Escape || k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Right || plain && k === Qt.Key_L) pane = "list"
        else if (back) {}      // there already
        // One of your own folders: ⌫ deletes it, after asking (SortMenus.qml), as its menu does
        else if ((k === Qt.Key_Backspace || k === Qt.Key_Delete) && win.folders[win.folder].own) win.menus.askDelete(win.folder)
        else if (k === Qt.Key_F2 && win.folders[win.folder].own) win.menus.askRename(win.folder)
        else return false
        return true
    }
}
