import QtQuick
import qs
import qs.kit

// The tasks a run or a project manager added, a card in its thread in place of a notification each (#4481,
// lib/added_card.py): those added in a row are one card. The same quiet card as another session's message
// (SessionMessage), which it stands in for (Thread.qml: from.kind "added").
// One task: its #N chip and title, and Open, Do task (while it is open with no session yet: a running one's Do task
// would stop it) and Undo. Several: "15 tasks added · #4466–#4480" and Undo, which takes them all back; folded to that
// line, as many runs report in a thread, a click opens the list, each row opening its task and having its own Do task.
// A task no longer there (undone, thrown away) or done is struck through (#4985), and Undo goes once none is left.
Rectangle {
    id: card
    required property var c
    property var from: ({})            // {kind: "added", tasks: [{id, number, title, undo}]}
    property string text: ""           // its words ("15 tasks added: #4466–#4480"), unused here
    property var linkMenu: null
    property var tasks: []             // the window's tasks: which are still there, done, or have a session
    property var keep: null            // Thread.qml's fromOpen: the view makes a row again, which would fold it back
    signal openNumber(int n)
    signal doNumber(int n)
    signal undo(var sids)

    readonly property var added: from.tasks || []
    readonly property bool many: added.length > 1
    function live(n) { return tasks.find(t => t.number === n) || null }
    function canDo(n) { const t = live(n); return !!t && !t.done && !t.session }
    function struck(n) { const t = live(n); return !t || !!t.done }
    // Newest first, as each was a change of its own: those still there
    readonly property var sids: added.filter(a => a.undo && live(a.number)).map(a => a.undo).reverse()

    readonly property string key: "added|" + (added.length ? added[0].id : "")
    property bool ownOpen: false
    readonly property bool open: many && (keep ? !!keep.fromOpen[key] : ownOpen)
    function toggle() { if (!many) return; if (keep) keep.toggleFrom(key); else ownOpen = !ownOpen }

    // "#4466–#4480" for a run of numbers, else them all (added.numbers)
    readonly property string range: {
        const ns = added.map(a => a.number).filter(n => n > 0).sort((a, b) => a - b)
        if (ns.length > 2 && ns[ns.length - 1] - ns[0] === ns.length - 1) return "#" + ns[0] + "–#" + ns[ns.length - 1]
        return ns.map(n => "#" + n).join(", ")
    }

    implicitHeight: open ? list.y + list.implicitHeight + 10 : head.height + 16
    radius: 10
    color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hover.hovered && many && !open ? 0.1 : 0.06)
    clip: true

    HoverHandler { id: hover; cursorShape: card.many ? Qt.PointingHandCursor : Qt.ArrowCursor }
    TapHandler {
        onTapped: point => {
            if (card.many) { if (!card.open || point.position.y < list.y - 4) card.toggle() }
            else if (card.added.length && card.live(card.added[0].number)) card.openNumber(card.added[0].number)
        }
    }

    Item {
        id: head
        x: 16; y: 8
        width: parent.width - 28
        height: 28
        // The buttons show their glyphs alone when their labels would cut the title (their tips say the rest)
        readonly property real want: lead.width + lead.spacing + named.implicitWidth + 8 + openButton.fullWidth * openButton.visible
                                     + doButton.fullWidth * doButton.visible + undoButton.fullWidth * undoButton.visible + 12
        readonly property bool tight: !card.many && want > width
        Row {
            id: lead
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            spacing: 8
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: Icons.g("list-checks")
                font.family: Icons.familyMedium; font.pixelSize: 15
                color: card.c.accent
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: card.many ? card.added.length + " tasks added" : "Task added"
                font.family: card.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                color: card.c.dim
            }
            NumberChip {
                anchors.verticalCenter: parent.verticalCenter
                c: card.c
                number: card.many || !card.added.length ? 0 : card.added[0].number || 0
                opens: true
                onOpen: card.openNumber(number)
            }
        }
        // The task's title, or the numbers of many, in what the buttons leave
        Text {
            id: named
            anchors.left: lead.right; anchors.leftMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(0, Math.min(implicitWidth, buttons.x - 8 - x))
            text: card.many ? card.range : card.added.length ? card.added[0].title : ""
            font.family: card.many ? card.c.mono : card.c.font
            font.pixelSize: card.many ? Theme.size.caption : Theme.size.body
            font.strikeout: !card.many && card.added.length > 0 && card.struck(card.added[0].number)
            color: card.many ? card.c.faint : card.c.text
            elide: Text.ElideRight
        }
        Row {
            id: buttons
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            AppButton {
                id: openButton
                visible: !card.many && card.added.length > 0 && !!card.live(card.added[0].number)
                compact: head.tight
                c: card.c; quiet: true
                glyph: "arrow-right"; label: "Open"
                tip: "Open the task"
                onClicked: card.openNumber(card.added[0].number)
            }
            AppButton {
                id: doButton
                visible: !card.many && card.added.length > 0 && card.canDo(card.added[0].number)
                compact: head.tight
                c: card.c; quiet: true
                glyph: "play"; label: "Do task"
                tip: "Start its run, without opening it"
                onClicked: card.doNumber(card.added[0].number)
            }
            AppButton {
                id: undoButton
                visible: card.sids.length > 0
                compact: head.tight
                c: card.c; quiet: true
                glyph: "undo"; label: "Undo"
                tip: card.many ? "Take back the " + card.sids.length + " tasks still here" : "Take the task back"
                onClicked: card.undo(card.sids)
            }
            Text {
                visible: card.many
                anchors.verticalCenter: parent.verticalCenter
                leftPadding: 6
                text: Icons.g(card.open ? "chevron-up" : "chevron-down")
                font.family: Icons.familyMedium; font.pixelSize: 14
                color: hover.hovered ? card.c.dim : card.c.faint
            }
        }
    }

    // Opened: each task on a row of its own, a click opening it, Do task at its end under the pointer
    Column {
        id: list
        visible: card.open
        x: 12; y: head.y + head.height + 4
        width: parent.width - 24
        Repeater {
            model: card.open ? card.added : []
            Rectangle {
                id: row
                required property var modelData
                readonly property bool here: !!card.live(modelData.number)
                width: list.width
                height: 30
                radius: 6
                color: rowHover.hovered && here ? Qt.rgba(card.c.primary.r, card.c.primary.g, card.c.primary.b, 0.08) : "transparent"
                HoverHandler { id: rowHover; cursorShape: row.here ? Qt.PointingHandCursor : Qt.ArrowCursor }
                TapHandler { onTapped: if (row.here) card.openNumber(row.modelData.number) }
                NumberChip {
                    id: chip
                    x: 4
                    anchors.verticalCenter: parent.verticalCenter
                    c: card.c
                    number: row.modelData.number || 0
                    opens: true
                    onOpen: card.openNumber(number)
                }
                Text {
                    anchors.left: chip.right; anchors.leftMargin: 10
                    anchors.right: go.visible ? go.left : parent.right; anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    text: row.modelData.title || ""
                    elide: Text.ElideRight
                    font.family: card.c.font; font.pixelSize: Theme.size.body
                    font.strikeout: !row.here || card.struck(row.modelData.number)
                    color: row.here ? card.c.text : card.c.faint
                }
                AppButton {
                    id: go
                    visible: rowHover.hovered && card.canDo(row.modelData.number)
                    anchors.right: parent.right; anchors.rightMargin: 2
                    anchors.verticalCenter: parent.verticalCenter
                    c: card.c; quiet: true
                    glyph: "play"; label: "Do task"
                    tip: "Start its run, without opening it"
                    onClicked: card.doNumber(row.modelData.number)
                }
            }
        }
    }
}
