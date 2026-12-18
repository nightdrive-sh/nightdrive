import QtQuick
import qs.kit

// ⌘P and the preview's Print: the marked files, or the picked one, to a printer here (Dashboard #3689), through the
// kit's AppPrintPanel (Viewer's ⌘P is the same panel). Files' part: nothing from the trash or inside an archive, the
// two-sided choice kept in its settings ("printDuplex"), and the marks dropped once they went, as a compress does.
AppPrintPanel {
    id: root
    required property var app             // FilesWindow: marked, picked, inArchive, trashShown, settings, setting(), say()
    c: app.look
    duplex: app.settings.printDuplex === true
    onDuplexChosen: on => app.setting("printDuplex", on)
    onSaid: (t, danger) => app.say(t, danger)
    onSent: app.marks = ({})
    onEnded: app.toList()

    function ask() {
        if (app.trashShown) return
        if (app.inArchive) { app.say("Take it out of the archive first (c, then p in a folder) to print it", true); return }
        open(app.marked.length ? app.marked : app.picked ? [app.picked] : [])
    }
}
