import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The story's files on the window's left: which story is open (a click switches, or makes a new one), then its tree,
// groups holding their items to any depth (Chapter 1 › Day 1 › its files), in the order the story keeps (.story.json).
// A click opens a file, or a group's own text, to write in; a click on a group's glyph folds it; a right click has
// what can be done to it (the same as the keys, shell.qml).
//
// From the keyboard (Esc in the text, shell.qml): ↑ ↓ open as they move, ⏎ back to the text; the rest are
// TreeKeys' (shell.qml hands them on).
AppSidebar {
    id: root
    required property QtObject store
    property bool active: false              // the keyboard is here: the picked row has the kit's frame
    signal opened(string id)                 // a click on a file: write in it
    signal storyMenu(Item anchor)            // the story's name clicked: the stories to switch to
    signal rowMenu(Item anchor, var row)     // a right click on a row
    signal newFile()
    property bool claudeButton: false        // one pane: the robot at the window's corner, as beside the text
    property bool claudeAsks: false          // it waits for an answer there
    signal claudeAsked()
    property bool onePane: false             // opening a file shows it in the tree's place
    readonly property Item storyAnchor: storyRow   // the stories' menu opens under it, from the keys too
    readonly property alias view: list      // ↓ ↑ j k pick the row pointed at in it (AppLook.stepFrom)
    // ⌥↑ ⌥↓ (shell.qml's move) remember the rows; the read after the move brings them moved, and they slide there (#5162).
    // By depth and title, as a move renames the files and so changes their ids
    function slideKey(r) { return r.depth + "|" + r.kind + "|" + r.title }
    readonly property ListSlide slide: ListSlide {
        rows: list.contentItem
        layout: () => list.forceLayout()
        key: item => item.modelData ? root.slideKey(item.modelData) : undefined
    }
    Connections { target: root.store; function onShownChanged() { Qt.callLater(root.slide.play) } }
    ownList: true
    title: "Story"
    titleSize: 19
    titleY: c.top - (c.compact ? 0 : 2) - 2
    FontMetrics { id: name17; font.family: root.c.mono; font.pixelSize: 17; font.weight: Font.Bold }
    contentTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)
    titleItems: [
        AppIconButton {
            c: root.c; glyph: "file-plus"; tip: "New file"; keys: "n"; tipAlign: "right"
            visible: root.store.project !== ""
            onClicked: root.newFile()
        },
        AppIconButton {
            visible: root.claudeButton
            c: root.c; glyph: "bot"; glyphSize: 16; tip: root.claudeAsks ? "Claude asks you something" : "Ask Claude about the story"; keys: "⌘J"; tipAlign: "right"
            picked: root.claudeAsks; glyphColor: root.claudeAsks ? root.c.primary : root.c.dim
            onClicked: root.claudeAsked()
        }
    ]

    // The story open, and the way to another
    AppNavRow {
        id: storyRow
        c: root.c
        glyph: "book-open-text"
        label: root.store.project || "No story yet"
        onClicked: root.storyMenu(storyRow)
        Text {
            anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
            text: Icons.g("chevron-down"); font.family: Icons.familyLight; font.pixelSize: 14
            color: root.c.dim
        }
    }
    AppNavSection { c: root.c; text: "Files"; visible: root.store.project !== "" }

    ListView {
        id: list
        TouchScroll { view: list }
        visible: root.store.project !== ""     // else the empty text below shares the height with it, half way down
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        spacing: 2
        boundsBehavior: Flickable.StopAtBounds
        model: root.store.shown
        currentIndex: root.store.index
        onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
        readonly property int step: 16        // a level's indent

        // In an Item: the list puts each delegate at its left, so the row's indent is its place inside
        delegate: Item {
            id: slot
            required property var modelData
            required property int index
            width: list.width
            height: row.height
            AppNavRow {
                id: row
                readonly property bool group: slot.modelData.kind === "group"
                readonly property bool folded: group && !!root.store.folded[slot.modelData.id]
                x: inset + slot.modelData.depth * list.step
                width: slot.width - x - inset
                c: root.c
                glyph: group ? (slot.modelData.id === "Characters" ? "users" : folded ? "folder" : "folder-open")
                     : slot.modelData.id === "Overview.md" ? "book-open" : "file-text"
                label: slot.modelData.title
                count: group && slot.modelData.children ? String(slot.modelData.children) : ""
                selected: slot.index === root.store.index
                active: root.active
                onClicked: {
                    root.store.pick(slot.modelData.id)
                    if (slot.modelData.doc) Qt.callLater(row.openIt)
                }
                // Once both taps have been told: one on the glyph only folds in one pane, where opening would take the
                // tree out of sight
                property bool glyphTapped: false
                function openIt() {
                    if (!(glyphTapped && root.onePane)) root.opened(slot.modelData.id)
                    glyphTapped = false
                }
                // A group's glyph folds it and unfolds it
                TapHandler {
                    enabled: row.group && slot.modelData.children > 0
                    target: null
                    onTapped: point => {
                        if (point.position.x >= 40) return
                        row.glyphTapped = !!slot.modelData.doc
                        root.store.fold(slot.modelData.id, !row.folded)
                    }
                }
                TapHandler {
                    acceptedButtons: Qt.RightButton
                    onTapped: { root.store.pick(slot.modelData.id); root.rowMenu(row, slot.modelData) }
                }
            }
        }
    }

    // In an Item of the column's room: the layout would stretch AppEmpty to the sidebar's edges, past its own width
    // (its room less the margins), and its centred lines ran to both edges (#4194)
    Item {
        visible: root.store.loaded && !root.store.project
        Layout.fillWidth: true
        Layout.fillHeight: true
        AppEmpty {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 12
            c: root.c
            room: parent.width - 48
            size: 13
            title: "No stories yet."
            text: "Click above to start one: it gets a folder in ~/\u2060Documents/\u2060Stories."   // word joiners: the path breaks after no slash
        }
    }
}
