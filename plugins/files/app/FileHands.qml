import QtQuick
import qs.kit

// The pointer on a file, wherever it shows (FileRow, FileTile, ColumnRow): marking clicks, the right click's menu, a
// drag out with the other marked ones (the window's FileDrag) and a drop onto a folder. What a plain click does is
// each one's own: tapped, doubleTapped. It fills the row, declared before what the row shows.
Item {
    id: root
    required property var app
    required property var file
    required property int index
    property bool own: true              // among the window's rows; another column's have no marks and no menu (ColumnRow)
    readonly property bool dropping: drop.containsDrag
    // A file in an archive isn't on disk to drag (c and p take it out), and nothing drops into one; nor in the trash
    readonly property bool onDisk: !app.trashShown && file.member === undefined
    // Out of another column it is the one file: the marks are the window's own column's
    function dragPaths() { return own ? app.dragPaths(file.path) : [file.path] }
    signal tapped()
    signal doubleTapped()
    anchors.fill: parent

    TapHandler {
        acceptedModifiers: Qt.NoModifier
        onTapped: root.tapped()
        onDoubleTapped: root.doubleTapped()
        // The picture a drag from here would carry, taken now: it isn't ready in time once the drag starts
        onPressedChanged: if (pressed && root.onDisk) root.app.drag.prepare(root.file, root.dragPaths().length)
    }
    // Ctrl-click marks or unmarks it, ⇧-click marks the rows from the anchor to it, ⌘⇧-click adds them (the window's
    // markTo). Not ⌘-click, as elsewhere: ⌘ + a press is Hyprland's window drag (hypr/bindings.lua) and never reaches
    // the app, so a click with Ctrl held is the physical Control key. One handler for every modifier: acceptedModifiers
    // wants them exact, and ⌘⇧ comes as Meta (Hyprland turns only some ⌘ keys into Ctrl). The plain click is the
    // handler above.
    TapHandler {
        acceptedModifiers: Qt.KeyboardModifierMask
        enabled: root.own
        onTapped: {
            const m = point.modifiers
            const cmd = (m & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
            if (m & Qt.ShiftModifier) root.app.markTo(root.index, cmd)
            else if (m & Qt.ControlModifier) { root.app.current = root.index; root.app.toggleMarkAt(root.index) }
            else return
            root.app.toList()
        }
    }
    // A right click, or a finger held on it: the menu of what the keys do to it, or to the marked ones when it is one of them (FileMenu, #4324)
    AppRightTap {
        id: menuTap
        enabled: root.own
        onTapped: (pt) => root.app.fileMenu.at(root.parent, root.index, pt.position)
    }
    DragHandler {
        target: null
        enabled: root.onDisk && !menuTap.held
        onActiveChanged: active ? root.app.drag.start(root, root.dragPaths()) : root.app.drag.release(root)
    }
    FileDrop {
        id: drop
        anchors.fill: parent
        enabled: root.file.dir && root.onDisk
        app: root.app; into: root.file.path
    }
}
