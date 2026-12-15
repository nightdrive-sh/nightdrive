import QtQuick
import qs

// The round ↓ over a conversation's end, as chat apps have it (#4948): shown while you read back (ClaudeFollow's on is
// false), a click glides to the newest line and the thread follows what comes again; it fades away once there. ⌘End
// does the same (ClaudeThread's field, the app's keys). Lines that come meanwhile don't pull the view down: this is
// the way back. Placed by ClaudeThread at the bottom centre of its list, over the rows.
Rectangle {
    id: toEnd
    required property var c
    required property var follow
    // How many lines wait below the view (Chat, #5228): a badge in the theme's colour at the ball's corner, none at 0
    property int count: 0
    readonly property bool shown: !follow.on && follow.view.count > 0 && follow.view.contentHeight > follow.view.height
    signal clicked()

    // The window's own colour, a step below the pane, with the line's edge: it reads over a reply's text and a bubble
    width: 36; height: 36; radius: 18
    color: hover.hovered ? c.raised : c.solid
    border.width: 1
    border.color: c.line
    opacity: shown ? (hover.hovered ? 1 : 0.94) : 0
    visible: opacity > 0
    Behavior on opacity { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }

    Text {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 1
        textFormat: Text.PlainText
        text: Icons.g("arrow-down")
        font.family: Icons.familyMedium; font.pixelSize: 16
        color: hover.hovered ? toEnd.c.title : toEnd.c.text
    }
    Rectangle {
        visible: toEnd.count > 0
        x: parent.width - width / 2 - 6; y: -6
        width: Math.max(18, badgeText.implicitWidth + 10); height: 18; radius: 9
        color: toEnd.c.primary
        Text {
            id: badgeText
            anchors.centerIn: parent
            textFormat: Text.PlainText
            text: toEnd.count > 999 ? "999+" : String(toEnd.count)
            font.family: toEnd.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.bold
            font.features: { "tnum": 1 }
            color: toEnd.c.solid
        }
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { enabled: toEnd.shown; onTapped: toEnd.clicked() }
}
