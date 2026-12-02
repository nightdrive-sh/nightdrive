import QtQuick

// Where one of Files' windows is, kept over Quickshell's reload on save (#4178; the kit's AppKeep in shell.qml keeps
// every window's): the folder or the trash, the file picked, the way back and forward, the filter with its text,
// scope and cursor, the view, the sidebar and preview as shown or hidden, the order, and which pane had the keys.
// Without it a reload opened one window in the sidebar's first folder.
QtObject {
    id: root
    required property var win             // FilesWindow

    // Plain values only: the reloaded config gets them as JSON
    readonly property var place: ({
        path: win.path,
        trash: win.trashShown,
        // The file asked for while the rows are read (keep), else the one picked
        select: win.keep || (win.picked ? win.picked.path : ""),
        history: win.history,
        future: win.future,
        archives: Object.keys(win.archive.known),
        columns: win.columnsOn,
        sidebar: win.sidebarChoice,
        preview: win.previewChoice,
        hidden: win.showHidden,
        sortBy: win.sortBy,
        reversed: win.reversed,
        filtering: win.filtering,
        filter: win.filter,
        below: win.below,
        contents: win.inContents,
        // focus, not activeFocus: a window not in front (Hyprland gave another the keys) still has its field
        typing: win.filtering && win.filterField.focus,
        cursor: win.filterField.cursorPosition,
        pane: win.pane,
        scroll: win.view.contentY - win.view.originY
    })

    // The list's scroll, put back once the kept folder's rows have come and settled (Settle starts a folder at the top)
    property real scrollTo: NaN
    property Connections settled: Connections {
        target: root.win
        enabled: !isNaN(root.scrollTo)
        function onShownChanged() {
            if (!root.win.shown.length) return
            const y = root.scrollTo
            root.scrollTo = NaN
            Qt.callLater(() => {
                const v = root.win.view
                v.forceLayout()
                const max = v.contentHeight + v.topMargin + v.bottomMargin - v.height
                v.contentY = v.originY + Math.max(-v.topMargin, Math.min(y, max - v.topMargin))
                if (root.win.current >= 0) v.positionViewAtIndex(root.win.current, ListView.Contain)
            })
        }
    }

    // The window's first place, in place of startPath and startFirst
    function resume(k) {
        for (const a of k.archives || []) win.archive.look(a)
        win.showHidden = !!k.hidden
        if (k.sortBy) win.sortBy = k.sortBy
        win.reversed = !!k.reversed
        win.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
        win.previewChoice = k.preview === undefined ? null : k.preview
        if (k.trash) win.showTrash()
        else win.enter(k.path || win.home, k.select || "")
        win.history = k.history || []
        win.future = k.future || []
        win.columnsOn = !!k.columns
        if (k.scroll > 0) scrollTo = k.scroll
        if (k.filtering && !k.trash) {
            win.startFilter(!!k.below, !!k.contents)
            win.filter = k.filter || ""
            win.filterField.text = win.filter
            win.filterField.cursorPosition = Math.min(k.cursor || 0, win.filter.length)
        }
        // The keys where they were, once the window is laid out: the field, the sidebar or the list
        Qt.callLater(() => {
            if (k.filtering && k.typing) win.filterField.forceActiveFocus()
            else if (k.pane === "side" && win.sidebarShown) win.toSide()
            else win.toList()
        })
    }
}
