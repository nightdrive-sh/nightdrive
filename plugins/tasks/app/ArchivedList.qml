import QtQuick
import qs
import qs.kit

// The archived projects, the page of the sidebar's Archived row (#5910): a row each (Status.archivedRows), its icon in
// its colour, its name, how many open tasks and when it was archived under it, and Unarchive at the right. A click
// opens the project as any other, ⏎ too; a brings it back (TaskKeys), a right click has the project's menu.
ListView {
    id: list
    required property var c
    property var rows: []
    property bool active: true
    property int current: -1            // the keys' row, -1 for none (as the list's, #4156)
    // The pick stays on its project when others come or go above it, as the list's (ListKeys.repick, #4766)
    property string pickedId: ""
    signal opened(var row)
    signal unarchive(var row)
    signal menu(var row, Item anchor)

    function notePicked() { const r = rows[current]; pickedId = r ? r.id : "" }
    onCurrentChanged: { notePicked(); if (current >= 0) positionViewAtIndex(current, ListView.Contain) }
    // Every read of the files gives new rows: the scroll is kept through it, as TaskList's
    onRowsChanged: {
        const y = contentY
        const i = pickedId ? rows.findIndex(r => r.id === pickedId) : -1
        model = rows
        current = i >= 0 ? i : Math.min(current, rows.length - 1)
        notePicked()
        forceLayout()
        contentY = Math.max(originY, Math.min(y, originY + contentHeight + bottomMargin - height))
    }
    function picked() { return rows[current] || null }
    function to(i) { current = Math.max(0, Math.min(rows.length - 1, i)) }
    function move(n) { to(current + n) }

    currentIndex: current
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    bottomMargin: 24
    TouchScroll { view: list }

    delegate: Item {
        id: line
        required property var modelData
        required property int index
        readonly property var r: modelData
        width: list.width
        height: list.c.compact ? 58 : 66

        AppRow {
            id: ground
            anchors.fill: parent
            anchors.leftMargin: 23; anchors.rightMargin: 23
            anchors.topMargin: 3; anchors.bottomMargin: 3
            c: list.c
            selected: line.index === list.current && list.active
            marked: line.index === list.current && !list.active
            // Not a tap on the button: both handlers only watch the press, so the row would open too (TaskLine, #4065)
            TapHandler { onTapped: if (!back.contains(back.mapFromItem(ground, point.position))) list.opened(line.r) }
            AppRightTap { onTapped: list.menu(line.r, ground) }
        }
        Text {
            id: icon
            x: 40; width: 22
            anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignHCenter
            text: Icons.g(line.r.glyph)
            font.family: Icons.familyLight; font.pixelSize: 17
            color: line.r.tint || list.c.dim
        }
        Column {
            anchors.left: icon.right; anchors.leftMargin: 14
            anchors.right: back.left; anchors.rightMargin: 16
            anchors.verticalCenter: parent.verticalCenter
            spacing: 3
            Text {
                width: parent.width
                textFormat: Text.PlainText
                text: line.r.name
                elide: Text.ElideRight
                font.family: list.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium
                color: list.c.title
            }
            Text {
                width: parent.width
                textFormat: Text.PlainText
                text: [line.r.count === 0 ? "No open tasks" : line.r.count + (line.r.count === 1 ? " open task" : " open tasks"),
                       line.r.at ? "Archived " + Regional.format(line.r.at, "medium") : ""].filter(x => x).join("  ·  ")
                elide: Text.ElideRight
                font.family: list.c.font; font.pixelSize: Theme.size.text
                color: list.c.dim
            }
        }
        AppButton {
            id: back
            anchors.right: parent.right; anchors.rightMargin: 40
            anchors.verticalCenter: parent.verticalCenter
            c: list.c
            quiet: true
            glyph: "archive-restore"
            label: "Unarchive"
            compact: list.width < 420
            tip: "Back among the projects"
            keys: "a"
            onClicked: list.unarchive(line.r)
        }
    }
}
