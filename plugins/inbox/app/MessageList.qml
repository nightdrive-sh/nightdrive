import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The messages, newest first, beside the sidebar: the search field (/, ⌘F), then a row each, its title and when it came
// over who sent it, with a paperclip and a count when it has files. An unread one has a dot and a brighter title, so
// what is new stands apart without a list of its own (the sidebar's Unread is that list). A click opens one; in a narrow
// window the list takes the whole width while it shows (shell.qml's onePane). While the sidebar is hidden its title is
// what the list shows (Inbox, Archive, a project), with a button to show the sidebar and one to search: the field is
// on the title's line only while it is used (/, ⌘F, the button), so a narrow list keeps its rows (#4404).
AppSidebar {
    id: root
    ownList: true
    required property QtObject store
    readonly property alias field: field
    readonly property alias view: list      // ↓ ↑ j k pick the row pointed at in it (AppLook.stepFrom)
    signal searchDone(bool clear)        // ⏎ or ↓ in the field: to the messages; Esc (clear): the search ended
    property bool active: false          // the keys move between the messages: the open one has the kit's frame
    property bool navShown: true
    property int barHeight: 54           // the message's bar: the line under the search is level with the one under it
    property int searchHeight: 22
    property real firstRow: 70           // the first message level with the sidebar's first row (Inbox)
    property int searchTop: 16           // level with the sidebar's logo (#3977)
    signal picked(string id)
    signal pickedRange(int index)        // ⇧-click: select from the open message to this one
    signal pickedOne(int index)          // Ctrl-click: this one in or out of the selection
    signal showNav()
    // The search shows while the sidebar does, or while it has the keys or words; else the title's line has its button
    readonly property bool searchShown: navShown || field.activeFocus || field.text !== ""
    // Too narrow for the files' and buttons' glyphs beside the sender (the list beside the message, sidebar hidden)
    readonly property bool narrow: width < 360
    title: searchShown ? "" : store.scopeName
    headerHeight: barHeight
    contentTop: searchShown ? searchTop : c.rowsTop - 2      // under the name as under the sidebar's logo (#5898); 2: the list's own top room
    titleItems: [
        AppIconButton {
            visible: !root.searchShown
            c: root.c; glyph: "search"; tip: "Search"; keys: "/"; tipAlign: "right"
            onClicked: root.field.forceActiveFocus()
        },
        AppIconButton {
            visible: !root.navShown
            c: root.c; glyph: "folder-tree"; tip: "Inbox, unread and archive"; keys: "Tab"; tipAlign: "right"
            onClicked: root.showNav()
        }
    ]

    // How long ago (Settings › Region past today): the time of day said little in a list of what sessions left (#4404)
    function when(iso) { return Regional.age(new Date(iso)) }

    AppSearchField {
        id: field
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + root.c.rowPad + root.c.dotPad
        Layout.rightMargin: root.navShown ? 20 : root.titleItemsWidth + 8    // on the title's line: short of its buttons
        Layout.preferredHeight: collapsed ? 0 : root.searchHeight        // held to the line's height, as Mail's
        Layout.bottomMargin: collapsed ? 0 : Math.max(10, root.firstRow - root.searchTop - root.searchHeight - 2)   // 2: the list's own top room
        collapsed: !root.searchShown
        c: root.c
        pixelSize: Theme.size.text
        placeholder: "Search " + root.store.scopeName.toLowerCase()
        onEdited: searchDelay.restart()
        onReturnPressed: { root.store.setSearch(text); root.searchDone(false) }
        onDownPressed: root.searchDone(false)
        onEscapePressed: root.searchDone(true)
    }
    // The command is asked again as the words are typed, a moment after the last key
    Timer { id: searchDelay; interval: 250; onTriggered: root.store.setSearch(field.text) }

    ListView {
        id: list
        TouchScroll { view: list }
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.leftMargin: root.c.inset      // as the sidebar's rows (#4147)
        Layout.rightMargin: root.c.inset
        clip: true
        spacing: 2
        model: root.store.messages
        currentIndex: root.store.index
        highlightFollowsCurrentItem: false
        onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
        boundsBehavior: Flickable.StopAtBounds

        delegate: AppRow {
            id: row
            required property var modelData
            required property int index
            readonly property bool unread: !modelData.read
            implicitHeight: rowCol.implicitHeight + 32     // as Mail's rows (#4404: a little more air)
            c: root.c
            // Selected (Selection.qml), or the open one; with several selected a thin frame shows where the keys are
            readonly property bool chosen: root.store.selection.has(modelData.id)
            selected: chosen || index === root.store.index && !root.store.selection.any
            active: root.active && !root.store.selection.any
            border.color: index === root.store.index && root.store.selection.any && root.active ? root.c.line
                : selected && active ? root.c.frame : "transparent"
            TapHandler { acceptedModifiers: Qt.NoModifier; onTapped: root.picked(row.modelData.id) }
            TapHandler { acceptedModifiers: Qt.ShiftModifier; onTapped: root.pickedRange(row.index) }
            TapHandler { acceptedModifiers: Qt.ControlModifier; onTapped: root.pickedOne(row.index) }
            Column {
                id: rowCol
                anchors.left: parent.left; anchors.leftMargin: root.c.rowPad + root.c.dotPad     // the dot's column
                anchors.right: parent.right; anchors.rightMargin: root.c.rowPad
                anchors.verticalCenter: parent.verticalCenter
                spacing: 7
                Item {
                    width: parent.width; height: titleText.implicitHeight
                    // Plain text: a title is a sender's data, which Qt would read as HTML if it held a tag
                    Text {
                        id: titleText
                        textFormat: Text.PlainText
                        anchors.left: parent.left; anchors.right: dateText.left; anchors.rightMargin: 8
                        elide: Text.ElideRight
                        text: row.modelData.title
                        font.family: root.c.font; font.pixelSize: Theme.size.text
                        font.weight: row.unread ? Theme.weight.demibold : Theme.weight.normal
                        color: row.selected || row.unread ? root.c.title : root.c.dim
                    }
                    // Unread: a dot in the row's left room, as Mail's, in a column of its own (AppLook.dotX, #4404)
                    Rectangle {
                        visible: row.unread
                        width: 6; height: 6; radius: 3
                        x: root.c.dotX; anchors.verticalCenter: titleText.verticalCenter
                        color: root.c.primary
                    }
                    Text {
                        id: dateText
                        anchors.right: parent.right; anchors.baseline: titleText.baseline
                        text: root.when(row.modelData.updated || row.modelData.at)
                        font.family: root.c.font; font.pixelSize: Theme.size.small
                        color: row.unread ? root.c.title : root.c.faint
                    }
                }
                Item {
                    width: parent.width; height: fromText.implicitHeight
                    Text {
                        id: fromText
                        textFormat: Text.PlainText
                        anchors.left: parent.left; anchors.right: extras.visible ? extras.left : parent.right; anchors.rightMargin: extras.visible ? 8 : 0
                        elide: Text.ElideRight
                        text: row.modelData.sender.short
                        font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.faint
                    }
                    // Files and buttons it has, as glyphs: what is in it before it is opened. 13 px, and 1 px down: the
                    // glyphs sit high in their line box, so centred they looked above the text (#4237). Not in a narrow
                    // list, where they took the sender's room (#4404): the message shows its files and buttons
                    Row {
                        id: extras
                        visible: !root.narrow
                        anchors.right: parent.right; anchors.verticalCenter: fromText.verticalCenter
                        anchors.verticalCenterOffset: 1
                        spacing: 8
                        Text {
                            visible: row.modelData.attachments > 0
                            text: Icons.g("paperclip") + " " + row.modelData.attachments
                            font.family: Icons.family; font.pixelSize: 13; color: root.c.faint
                        }
                        Text {
                            visible: row.modelData.actions > 0
                            text: Icons.g("square-mouse-pointer")
                            font.family: Icons.family; font.pixelSize: 13; color: root.c.faint
                        }
                    }
                }
            }
        }
        Text {
            visible: root.store.loaded && !root.store.messages.length
            anchors.horizontalCenter: parent.horizontalCenter; y: 24
            width: parent.width - 32
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: root.store.error ? root.store.error
                : root.store.search.trim() ? "No message has " + root.store.search.trim()
                : root.store.view === "archive" ? "Nothing archived yet."
                : root.store.view === "unread" ? "Nothing unread."
                : "Nothing here yet."
            font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.store.error ? root.c.danger : root.c.faint
        }
    }
}
