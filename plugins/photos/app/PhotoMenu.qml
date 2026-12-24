import QtQuick
import qs.kit

// A right click's menus: a photo's (on the timeline or open; the marked ones when it is one of them) and a sidebar row's.
// Each row does what its key does (PhotoActions)
Item {
    id: root
    required property QtObject c
    required property var acts
    required property var cloud             // Cloud.qml
    required property var store
    required property var viewer
    required property var grid
    property string view                    // the sidebar row the menu is for

    function photos(item, at) {
        const t = acts.targets()
        if (!t.length) return
        const open = viewer.open ? [] : [{ id: "open", text: "Open", glyph: "maximize-2", keys: "⏎" }]
        const files = { id: "files", text: "Open in Files", glyph: "external-link" }, free = !acts.locked(t)
        menu.openAt(item, at, open.concat(acts.inTrash
            ? [{ id: "restore", text: "Restore", glyph: "undo-2", keys: "U" }, { id: "remove", text: "Delete for Good…", glyph: "trash-2", keys: "D", line: true }]
            : (free ? [{ id: "move", text: "Move to…", glyph: "folder-input", keys: "M" }] : []).concat([{ id: "copy", text: "Copy", glyph: "copy", keys: "⌘C" }],
                        t.some(p => !p.file.startsWith("Wallpapers/")) ? [{ id: "wallpaper", text: "Copy to Wallpapers", glyph: "wallpaper" }] : [],
                        t.length === 1 && (free || t[0].here) ? [files] : [],
                        cloud.on && !cloud.reads ? [{ id: "keep", text: "Keep on This Computer", glyph: "pin", checked: t.every(p => p.kept) }] : [], free ? [{ id: "remove", text: "Move to Trash", glyph: "trash-2", keys: "D", line: true }] : [])))
    }
    function row(name, item, at) {
        view = name
        const f = store.folders.find(k => k.folder === name), kind = name === "" ? "top" : name === store.trash ? "trash" : f ? f.kind : ""
        const files = { id: "folderFiles", text: "Open in Files", glyph: "external-link" }
        const items = kind === "trash" || kind === "screenshots" ? [] : [{ id: "newFolder", text: name ? "New Folder in It…" : "New Folder…", glyph: "folder-plus", keys: name ? "" : "⌘⇧N" }]
        if (kind === "folder") items.push(f.hidden ? { id: "show", text: "Show " + (f.hiddenBy === name ? "" : f.hiddenBy + " ") + "on the Timeline", glyph: "eye", by: f.hiddenBy }
                                                  : { id: "hide", text: "Hide from the Timeline", glyph: "eye-off" })
        if (kind !== "trash") items.push(files)
        if ((kind === "trash" ? store.trashCount : kind === "screenshots" ? f.count : 0) > 0)
            items.push({ id: "empty", text: kind === "trash" ? "Empty Trash…" : "Move All to Trash", glyph: "trash-2", line: items.length > 0 })
        if (items.length) menu.openAt(item, at, items)
    }
    // For the Menu key: at the picked photo
    function atPicked() {
        const r = viewer.open ? null : grid.place(grid.index)
        photos(grid, r ? Qt.point(r.x + 12, r.y + Math.min(r.height, 60)) : Qt.point(grid.width / 2 - 130, 80))
    }

    AppMenu {
        id: menu
        c: root.c
        search: false
        menuWidth: 260
        onPicked: item => {
            const a = root.acts
            switch (item.id) {
            case "open": root.viewer.show(root.grid.index); break
            case "move": a.askMove(); break
            case "copy": a.copy(); break
            case "wallpaper": a.put(a.targets(), "Wallpapers"); break
            case "files": a.openInFiles(a.targets()[0].file); break
            case "keep": root.cloud.keep(a.targets(), !item.checked); break
            case "restore": a.restore(a.targets()); break
            case "remove": a.remove(); break
            case "newFolder": a.askNewFolder(root.view); break
            case "hide": a.hide(root.view, true); break
            case "show": a.hide(item.by, false); break
            case "folderFiles": a.openInFiles(root.view); break
            case "empty": a.emptyView(root.view); break
            }
        }
    }
}
