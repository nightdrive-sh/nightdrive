import QtQuick
import Quickshell
import qs
import qs.kit

// Quick tasks, the sidebar's view below Needs you (#4489): a row each, its icon, its title, and where it came
// from under it (the notification's app and text, or a step's task), Open or Run and a tick at the right. A click opens
// it, ⏎ too; r runs its command; Ctrl+D or the tick clears it (TaskKeys). Opening alone doesn't clear it.
ListView {
    id: list
    required property var c
    required property var quick         // QuickData
    property bool active: true
    signal openNumber(int n)

    model: quick.rows
    currentIndex: quick.current
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    bottomMargin: 24
    TouchScroll { view: list }
    onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)

    delegate: Item {
        id: line
        required property var modelData
        required property int index
        readonly property var r: modelData
        readonly property string icon: r.app ? (r.app.icon || r.app.entry || "") : ""
        readonly property string glyph: Icons.map[r.icon] !== undefined ? r.icon : ""
        width: list.width
        // A title on two lines makes the row taller by its second line (#4511)
        height: Math.max(list.c.compact ? 58 : 66, texts.height + (list.c.compact ? 18 : 26))

        AppRow {
            anchors.fill: parent
            anchors.leftMargin: 23; anchors.rightMargin: 23
            anchors.topMargin: 3; anchors.bottomMargin: 3
            c: list.c
            selected: line.index === list.quick.current && list.active
            marked: line.index === list.quick.current && !list.active
            TapHandler { onTapped: { list.quick.current = line.index; list.quick.open(line.r, n => list.openNumber(n)) } }
        }
        // The Lucide icon of what it came from (#4518), else the app's own where its theme has one, else a glyph: a
        // step's list check, another's bell. It sits level
        // with the title's first line, as the other lists' marks do, not between the title and its source (#4511)
        Image {
            id: appIcon
            x: 40; width: 22; height: 22
            y: texts.y + Math.round((titleText.lineH - height) / 2)
            sourceSize.width: 44; sourceSize.height: 44
            source: line.glyph ? "" : line.icon.startsWith("/") ? "file://" + line.icon : line.icon ? Quickshell.iconPath(line.icon, true) : ""
            visible: status === Image.Ready
            fillMode: Image.PreserveAspectFit
        }
        Text {
            visible: !appIcon.visible
            anchors.centerIn: appIcon
            text: Icons.g(line.glyph || (line.r.kind === "step" ? "list-checks" : "bell"))
            font.family: Icons.familyLight; font.pixelSize: 17
            color: list.c.dim
        }
        Column {
            id: texts
            anchors.left: appIcon.right; anchors.leftMargin: 14
            anchors.right: buttons.left; anchors.rightMargin: 16
            anchors.verticalCenter: parent.verticalCenter
            spacing: 3
            Text {
                id: titleText
                readonly property real lineH: lineCount > 0 ? height / lineCount : height
                width: parent.width
                text: line.r.title
                wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
                font.family: list.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium
                color: list.c.title
            }
            Text {
                width: parent.width
                text: line.r.kind === "step"
                      ? "#" + line.r.task.number + "  " + line.r.task.title
                      : [line.r.app ? line.r.app.name : "", (line.r.body || "").split("\n")[0]].filter(x => x).join("  ·  ")
                elide: Text.ElideRight
                font.family: list.c.font; font.pixelSize: Theme.size.text
                color: list.c.dim
            }
        }
        Row {
            id: buttons
            anchors.right: parent.right; anchors.rightMargin: 40
            anchors.verticalCenter: parent.verticalCenter
            spacing: 8
            AppButton {
                visible: !!line.r.cmd
                c: list.c
                quiet: true
                glyph: "terminal"
                label: "Run"
                tip: line.r.cmd + "\nIn a terminal: success clears it"
                keys: "r"
                onClicked: list.quick.run(line.r)
            }
            AppButton {
                c: list.c
                tinted: true
                glyph: "check"
                tip: "Dealt with: clear it"
                keys: "Ctrl D"
                onClicked: list.quick.clear(line.r)
            }
        }
    }
}
