import QtQuick
import qs
import QtQuick.Layouts
import qs.kit

// The sidebar: the search field (/, ⌘F), then the notes, newest first, each with its title and when it was saved over its
// first line of text; while a search is on, the notes it found, each over the first line where the words are. A click
// opens one; in a narrow window the list takes the whole width while it shows (shell.qml's onePane). Its title is the
// folder or tag picked (NavSidebar.qml), and while that sidebar is hidden a button by it shows it. A row dragged sideways
// goes to a folder there (NoteDrag.qml). Marked notes (Marks.qml) have the kit's checked bar, cut ones (x) are faded
// until p moves them.
AppSidebar {
    id: root
    ownList: true
    required property QtObject store
    required property QtObject search    // NoteSearch
    readonly property alias field: field
    readonly property alias view: list      // ↓ ↑ j k pick the row pointed at in it (AppLook.stepFrom)
    signal searchDone(bool clear)        // ⏎ or ↓ in the field: to the notes found; Esc (clear): the search ended
    property bool active: false          // the keys move between the notes: the open one has the kit's frame
    property bool showNew: false         // one pane: the note's header, where New is, doesn't show beside the list
    property bool navShown: true         // the folders and tags beside it
    required property QtObject drag      // NoteDrag
    required property QtObject marks     // Marks
    property var cutSet: ({})            // Batch.cutSet: {id: true} for the notes x cut
    signal picked(string id)
    property bool claudeButton: false    // one pane too: the robot at the window's corner
    signal claudeAsked()
    signal newNote()
    signal showNav()
    // Beside the folders, the one picked shows there, and the search field takes the title's line; without them the
    // title says which folder or tag the list is, with a search button: the field takes that line only while it is used
    // (/, ⌘F, the button), so a narrow list keeps its rows (#4404)
    readonly property bool searchShown: navShown || field.activeFocus || field.text !== ""
    // With all the notes it is the app's name, as over the folders, and drawn as their logo (#6070)
    title: searchShown ? "" : store.scopeTag || store.scopeFolder ? store.scopeName : "Notes"
    // Beside the folders the search is level with their logo, and the first note's top with All notes'
    // (c.rowsTop), as Contacts' and Deck's (#3977); no line under the header
    readonly property int searchTop: c.barTop
    contentTop: searchShown ? searchTop : c.rowsTop - 2      // under the name as under the sidebar's logo (#5898); 2: the list's own top room
    titleItems: [
        AppIconButton {
            visible: !root.searchShown
            c: root.c; glyph: "search"; tip: "Search"; keys: "/"; tipAlign: "right"
            onClicked: root.field.forceActiveFocus()
        },
        AppIconButton {
            visible: !root.navShown
            c: root.c; glyph: "folder-tree"; tip: "Folders and tags"; keys: "f"; tipAlign: "right"
            onClicked: root.showNav()
        },
        AppIconButton {
            visible: root.showNew
            c: root.c; glyph: "plus"; tip: "New note"; keys: "n"; tipAlign: "right"
            onClicked: root.newNote()
        },
        AppIconButton {
            visible: root.claudeButton
            c: root.c; glyph: "bot"; glyphSize: 16; tip: "Ask Claude about your notes"; keys: "⌘J"; tipAlign: "right"
            onClicked: root.claudeAsked()
        }
    ]

    // How long ago: "6 min", "3 h" today (the time of day said little, #4404), then the region's way (Settings › Region):
    // Yesterday, "Tue" this week, "28.10." this year, else the whole date
    function when(iso) { return Regional.age(new Date(iso)) }

    AppSearchField {
        id: field
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + root.c.rowPad
        Layout.rightMargin: root.navShown ? 20 : root.titleItemsWidth + 8    // on the title's line: short of its buttons
        Layout.preferredHeight: collapsed ? 0 : 36
        Layout.bottomMargin: collapsed ? 0 : Math.max(10, root.c.rowsTop - root.searchTop - 36 - 2)     // 2: the list's own top room
        collapsed: !root.searchShown
        c: root.c
        pixelSize: Theme.size.text
        placeholder: "Search notes"
        onEdited: root.search.query = text
        onReturnPressed: root.searchDone(false)
        onDownPressed: root.searchDone(false)
        onEscapePressed: root.searchDone(true)
    }
    // The search's count, or why it found nothing
    Text {
        visible: root.search.active && !!root.search.found && (root.search.found.length > 0 || root.search.error !== "")
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + root.c.rowPad; Layout.rightMargin: 20; Layout.bottomMargin: 6
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: !root.search.found ? "" : root.search.error
            || (root.store.shown.length === 1 ? "1 note" : root.store.shown.length + " notes")
        font.family: root.c.font; font.pixelSize: Theme.size.caption
        color: root.search.error ? root.c.danger : root.c.faint
    }

    ListView {
        id: list
        TouchScroll { view: list }
        // A plain click on the free space lets go of the marks (#4949)
        AppBlankTap { view: list; onBlank: root.marks.clear() }
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.leftMargin: root.c.inset      // as the sidebar's rows (#4147)
        Layout.rightMargin: root.c.inset
        clip: true
        spacing: 2
        model: root.store.shown
        currentIndex: root.store.index
        highlightFollowsCurrentItem: false
        onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
        boundsBehavior: Flickable.StopAtBounds

        delegate: AppRow {
            id: row
            required property var modelData
            required property int index
            implicitHeight: 66      // a little more air than 58 (#4404)
            c: root.c
            selected: index === root.store.index
            checked: root.marks.has(modelData)
            opacity: root.cutSet[modelData.id] ? 0.5 : 1
            active: root.active
            TapHandler { acceptedModifiers: Qt.NoModifier; onTapped: root.picked(row.modelData.id) }
            // Ctrl-click marks or lets go of it, ⇧-click marks the notes from the picked one to it, ⌘⇧-click beside the
            // marks, as in Files and Tasks: not ⌘-click, which is Hyprland's window drag. One handler for every
            // modifier, as acceptedModifiers wants them exact and ⌘⇧ comes as Meta.
            TapHandler {
                acceptedModifiers: Qt.KeyboardModifierMask
                onTapped: {
                    const m = point.modifiers
                    if (m & Qt.ShiftModifier) root.marks.markTo(row.index, (m & (Qt.ControlModifier | Qt.MetaModifier)) !== 0)
                    else if (m & Qt.ControlModifier) root.marks.toggleAt(row.index)
                }
            }
            // Dragged (towards the folders) it moves; the wheel still scrolls the list
            DragHandler {
                target: null
                grabPermissions: PointerHandler.TakeOverForbidden
                cursorShape: Qt.ClosedHandCursor
                onActiveChanged: if (active) root.drag.start(row.modelData); else root.drag.end()
                onCentroidChanged: if (active) root.drag.over(centroid.scenePosition)
            }
            Column {
                anchors.left: parent.left; anchors.leftMargin: root.c.rowPad
                anchors.right: parent.right; anchors.rightMargin: root.c.rowPad
                anchors.verticalCenter: parent.verticalCenter
                spacing: 6
                Item {
                    width: parent.width; height: titleText.implicitHeight
                    // Plain text: a title is the user's (or Claude's) data, which Qt would read as HTML if it held a tag
                    Text {
                        id: titleText
                        textFormat: Text.PlainText
                        anchors.left: parent.left; anchors.right: dateText.left; anchors.rightMargin: 8
                        elide: Text.ElideRight
                        text: row.modelData.title
                        font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
                        color: row.selected ? root.c.title : root.c.text
                    }
                    Text {
                        id: dateText
                        anchors.right: parent.right; anchors.baseline: titleText.baseline
                        text: root.when(row.modelData.modified)
                        // Faint fell too low on the checked bar of a marked note: lighter there, as Files' (FileRow.quiet)
                        font.family: root.c.font; font.pixelSize: Theme.size.small
                        color: row.checked ? Qt.lighter(root.c.dim, 1.3) : root.c.faint
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    width: parent.width; elide: Text.ElideRight
                    // Found: the first line with the words, without its list, quote or heading mark
                    text: (row.modelData.lines && row.modelData.lines.length
                           ? row.modelData.lines[0].replace(/^([-*+>]|\d+[.)]|#{1,6})\s+(\[[ xX]\]\s+)?/, "")
                           : row.modelData.excerpt) || " "
                    font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.dim
                }
            }
        }
        // A folder or tag with no notes (a new folder, or a search that found none in it)
        Text {
            visible: root.store.loaded && !root.store.shown.length && root.store.notes.length > 0
                     && !(root.search.active && root.search.found !== null && !root.search.found.length)
            anchors.horizontalCenter: parent.horizontalCenter; y: 24
            width: parent.width - 32
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: root.search.active ? "None of them in " + root.store.scopeName
                : root.store.scopeTag ? "No note has " + root.store.scopeName
                : "No notes in " + root.store.scopeName + " yet.\nNew (n) writes one here; drag one here from All notes."
            font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.normal; color: root.c.faint
        }
        Text {
            visible: root.search.active && root.search.found !== null && !root.search.found.length && !root.search.error
            anchors.horizontalCenter: parent.horizontalCenter; y: 24
            width: parent.width - 32
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: "No note has " + root.search.query.trim()
            font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.faint
        }
    }
}
