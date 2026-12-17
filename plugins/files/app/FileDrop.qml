import QtQuick

// Where files are dropped into a folder: its row or tile, a list's free space (the folder shown), a part of the path at
// the top. While a drag of Files' is over it, the window's DropLabel says what letting go does. The sidebar has its own
// (SidebarDrop).
DropArea {
    id: root
    required property var app
    required property string into
    keys: ["text/uri-list"]
    onEntered: e => app.dropLabel.over(root, e.source, into, e.x, e.y)
    onPositionChanged: e => app.dropLabel.over(root, e.source, into, e.x, e.y)
    onDropped: e => app.acts.dropped(e, into, false)
}
