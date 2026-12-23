import QtQuick
import Quickshell
import Quickshell.Hyprland
import qs
import qs.kit
import "Format.js" as Format

// Files dragged out of the list (the kit's AppDragOut), as text/uri-list: into another app (a mail, a chat, a browser's
// upload), onto a folder in the list or the sidebar, or another Files window. What follows the pointer is the file's
// glyph and name, or how many are dragged.
AppDragOut {
    id: root
    property var paths: []
    actions: Qt.CopyAction | Qt.MoveAction
    chip { maxWidth: 280; elide: Text.ElideMiddle; textSize: Theme.size.body; ground: c.sel; edge: c.frame }
    source: carrier
    // What a DropArea's drag or drop came from, if it is a drag of Files', this window's or another's (this one knew
    // only its own, so from one window to another it copied, #5028), else null: { paths, option }
    function from(source) { return source && source.filesDrag === true ? source : null }

    // Whether ⌥ is held. Qt has the keys to itself while a drag runs and QML's drag events don't tell of modifiers (nor
    // is ⌥ Alt on a Mac layout, but level 3), so Hyprland tells: hypr/files-drag.lua, as long as the drag is on.
    // From the press on, as Quickshell connects to Hyprland only as it is first used
    property bool armed: false
    Connections {
        target: root.armed ? Hyprland : null
        function onRawEvent(e) {
            if (e.name === "custom" && e.data.startsWith("files-drag-option ")) carrier.option = e.data.endsWith("1")
        }
    }
    function watchOption(on) {
        Quickshell.execDetached(["hyprctl", "eval", "if NightdriveFilesDrag then NightdriveFilesDrag(" + on + ") end"])
    }

    function start(item, ps) {
        if (active || !ps.length) return
        paths = ps
        carrier.option = false
        watchOption(true)
        carry(item, { "text/uri-list": ps.map(Format.url).join("\r\n") + "\r\n" })
    }
    onActiveChanged: if (!active) { paths = []; watchOption(false) }
    // As a row is pressed: the chip for the files it would drag (that row's, or the marked ones with it)
    function prepare(file, count) {
        armed = true
        if (count > 1) picture("files", count + " items")
        else picture(Format.glyph(file), file.name)
    }

    Item {
        id: carrier
        readonly property bool filesDrag: true
        readonly property var paths: root.paths
        property bool option: false
    }
}
