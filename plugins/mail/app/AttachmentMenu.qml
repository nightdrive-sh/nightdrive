import QtQuick
import Quickshell
import qs
import qs.kit

// A right click on an attachment's chip (Attachments.qml, #4307): Open, Save to Downloads, Save to… a folder picked
// in the desktop's file picker, and with two or more attachments Save All to…. Save to… starts in the folder picked
// the last time, kept in Mail's settings (saveDir), as a download folder is usually picked again. One per Thread, in
// its window (a message's own window has its own): the kit's AppMenu draws in the window it is in. The saves go
// through the window's savePart / saveAll, so the toast after them is the same as a click's (Open, Show in folder).
Item {
    id: root
    required property var app             // shell.qml's window: openPart, savePart, saveAll, settings, setting
    required property var nm              // Notmuch.qml: the folder picker
    required property QtObject c

    readonly property bool shown: menu.shown   // the chip's tip keeps out of its way

    // Where Save to… opens: the last folder picked, else the downloads folder
    readonly property string start: app.settings.saveDir
        || Quickshell.env("XDG_DOWNLOAD_DIR") || Quickshell.env("HOME") + "/Downloads"

    // chip: the chip clicked; pos: the click in its coordinates
    function show(chip, pos, msg, f) {
        spot.parent = chip
        spot.x = pos.x - 24                  // AppMenu shows 24 px right of its anchor: the corner at the pointer
        spot.y = pos.y
        menu.open(spot, items(msg, f))
    }
    function items(msg, f) {
        const rows = [
            { text: "Open", glyph: "external-link", run: () => app.openPart(msg, f) },
            { text: "Save to Downloads", glyph: "download", run: () => app.savePart(msg, f) },
            { text: "Save to…", glyph: "folder-input", run: () => saveTo(msg, [f]) }
        ]
        if (msg.files.length > 1)
            rows.push({ text: "Save All to…", glyph: "folder-down", run: () => saveTo(msg, msg.files) })
        return rows
    }
    function saveTo(msg, files) {
        nm.pickDir(start, dir => {
            if (!dir) return                  // cancelled
            app.setting("saveDir", dir)
            if (files.length === 1) app.savePart(msg, files[0], dir)
            else app.saveAll(msg, dir)
        })
    }

    Item { id: spot; width: 1; height: 0 }
    AppMenu {
        id: menu
        c: root.c
        search: false
        menuWidth: 240
        onPicked: item => item.run()
    }
}
