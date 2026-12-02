import QtQuick
import qs
import QtQuick.Layouts
import qs.kit

// The thread list's column: the search, the list (ThreadRow.qml, its keys in ListKeys.qml), Empty Trash (or Spam) and
// the quiet line for what just happened. Apart from shell.qml, which places it between the folders and the open thread.
//
// In one pane it fills the window, and while the thread shows it is there at no width: it keeps the keyboard, so j k
// and the rest go on working from the thread.
Rectangle {
    id: root
    required property var win
    required property var ops           // Actions.qml
    required property var writer        // Writing.qml
    required property var panes
    required property var sheet
    required property var reader
    readonly property QtObject c: win.look
    readonly property alias list: list
    readonly property alias search: search
    ListKeys { id: keys; win: root.win; ops: root.ops; writer: root.writer; panes: root.panes; sheet: root.sheet; reader: root.reader; cut: root.win.cuts }
    // A third of a wide window, up to 460: at 370 the names and subjects were cut short even in a big one (#4237)
    Layout.preferredWidth: win.onePane ? (win.readerOpen ? 0 : -1) : Math.max(280, Math.min(460, win.width * 0.32 - 20))
    Layout.fillWidth: win.onePane && !win.readerOpen
    Layout.fillHeight: true
    clip: true
    color: "transparent"
    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        AppSearchField {
            id: search
            Layout.fillWidth: true
            Layout.margins: 28
            Layout.leftMargin: c.inset + c.rowPad     // where the rows' text starts (#4147)
            Layout.topMargin: win.barTop    // level with the folders' logo (#3977)
            Layout.preferredHeight: 36
            Layout.bottomMargin: 0
            c: win.look
            pixelSize: Theme.size.text
            onEdited: searchDelay.restart()
            onEscapePressed: { text = ""; win.reload(false); list.forceActiveFocus() }
            onReturnPressed: list.forceActiveFocus()
            onDownPressed: list.forceActiveFocus()
            // Tab while searching switches all folders and this one, as ⌥F does (and Tab in Files' filter)
            Keys.onPressed: e => { if ((e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) && win.searcher.on) { win.searcher.toggle(); e.accepted = true } }
            // ⌥F with a Mac layout's ⌥ (AppOption): it would type its character, and the window's Alt+F never sees it
            keyFilter: e => { win.option.pressed(e); win.searcher.optionKey(e) }
            Keys.onReleased: e => win.option.released(e)
            Timer { id: searchDelay; interval: 150; onTriggered: win.reload(false) }
        }
        // No line under the search (#3977, as the other apps')
        // With a search on: in all folders but Spam and Trash, or only the one picked (⌥F; Search.qml). Its parts are
        // short, so it fits the narrowest list (250 px) as it is.
        AppSegments {
            visible: win.searcher.on
            Layout.leftMargin: c.inset + c.rowPad
            Layout.topMargin: 14
            c: win.look
            options: [{ label: "All folders", tip: "Every folder but Spam and Trash", keys: "⌥F" },
                      { label: win.folders[win.folder].name, tip: "Only " + win.folders[win.folder].name, keys: "⌥F" }]
            current: win.searcher.all ? 0 : 1
            onPicked: i => { if ((i === 0) !== win.searcher.all) win.searcher.toggle(); list.forceActiveFocus() }
        }
        ListView {
            id: list
            Layout.fillWidth: true
            // The view itself is inset: ListView places its delegates at x 0.
            Layout.leftMargin: c.inset      // as the folders' rows (#4147)
            Layout.rightMargin: c.inset + 1  // and the line on the right, inside this pane (the sidebar has it outside its column)
            Layout.fillHeight: true
            clip: true
            model: win.threads
            currentIndex: win.current
            boundsBehavior: Flickable.StopAtBounds
            highlightMoveDuration: 0
            TouchScroll { view: list }
            spacing: 2
            // The rest of the gap under the search, so the first message is level with the first folder
            topMargin: win.searcher.on ? 12 : Math.max(8, win.rowsTop - win.barTop - 36)
            bottomMargin: 12
            focus: true
            Keys.onPressed: e => keys.pressed(e)
            Keys.onReleased: e => win.option.released(e)
            delegate: ThreadRow { win: root.win; ops: root.ops; writer: root.writer; panes: root.panes }
            Text {
                visible: win.threads.length === 0
                anchors.centerIn: parent
                text: "Nothing here"; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.small
            }
        }
        // In Trash or Spam: emptying it, which asks first
        AppKeyAction {
            readonly property string dir: win.folders[win.folder].dir
            Layout.leftMargin: c.inset + c.rowPad
            Layout.topMargin: 8
            Layout.bottomMargin: 24
            // (not over a search of all folders: what it found isn't in Trash or Spam)
            visible: (dir === "Trash" || dir === "Spam") && win.threads.length > 0 && !win.searcher.wide
            c: win.look
            keys: "⌘⇧⌫"; label: "Empty " + dir; hoverColor: c.danger
            onClicked: ops.emptyFolder()
        }
    }
    Rectangle { visible: !win.onePane; anchors.right: parent.right; width: 1; height: parent.height; color: c.divider }
}
