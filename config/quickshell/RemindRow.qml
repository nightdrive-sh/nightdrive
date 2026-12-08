import QtQuick

// One reminder in RemindToast's card (#4269): its icon, message and note, and Done and Later. Later opens a small menu
// of three in the row's own place (15 min, 1 h, Tomorrow 9:00, and ‹ back; and Make a task with Tasks on, #4273): the toast surface takes clicks only on the
// card (ToastStack's mask), so a popup beside it couldn't be clicked. The row only says what was picked; RemindToast
// runs `remind` and takes it away.
Item {
    id: row
    required property var modelData
    property bool swipeable: false        // several rows: each swipes on its own (one row: the whole card does)
    property bool choosing: false         // Later's menu is up
    signal done()
    signal later(string choice)           // "15", "60" or "tomorrow": remind later's choices (remind_open.LATER)
    signal closed()                       // swiped off: not done, still open
    signal makeTask()                     // Later's menu, with Tasks on (#4273): a task due today, the reminder Done

    height: 58
    // Inside the card (Toast clips it)
    transform: Translate { x: swipe.dx }
    opacity: 1 - swipe.fade
    SwipeOff { id: swipe; enabled: row.swipeable; onGone: row.closed() }

    Text {
        id: ico
        anchors { left: parent.left; leftMargin: 18; verticalCenter: parent.verticalCenter }
        text: Icons.g("alarm-clock")
        font { family: Icons.family; pixelSize: 20 }
        color: Theme.accent
    }
    Column {
        anchors { left: ico.right; leftMargin: 14; right: buttons.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
        spacing: 3
        Text {
            width: parent.width
            text: row.modelData.message
            textFormat: Text.PlainText   // outside data: an <img> would be fetched (#4758)
            color: Theme.text
            elide: Text.ElideRight
            font { family: Theme.font; pixelSize: Theme.size.text }
        }
        Text {   // why it comes now: missed, on arriving at work, on waking (remind_events.py)
            width: parent.width
            visible: text !== ""
            text: row.modelData.note || ""
            textFormat: Text.PlainText   // outside data: an <img> would be fetched (#4758)
            color: Theme.dim
            elide: Text.ElideRight
            font { family: Theme.font; pixelSize: Theme.size.caption }
        }
    }

    Row {
        id: buttons
        anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
        spacing: 6
        Pill { visible: !row.choosing; text: "Later"; onClicked: row.choosing = true }
        Pill { visible: !row.choosing; text: "Done"; strong: true; onClicked: row.done() }
        Pill { visible: row.choosing; icon: "chevron-left"; onClicked: row.choosing = false }
        Pill { visible: row.choosing; text: "15 min"; onClicked: row.later("15") }
        Pill { visible: row.choosing; text: "1 h"; onClicked: row.later("60") }
        Pill { visible: row.choosing; text: "Tomorrow 9:00"; onClicked: row.later("tomorrow") }
        Pill { visible: row.choosing && RemindOpen.tasksOn; text: "Make a task"; onClicked: row.makeTask() }
    }

    // A round button as Dismiss was; strong: the theme's colour round it (Done, the one meant)
    component Pill: Rectangle {
        id: pill
        property string text: ""
        property string icon: ""
        property bool strong: false
        signal clicked()
        width: (icon ? glyph.implicitWidth : label.implicitWidth) + (icon ? 18 : 24)
        height: 28
        radius: 14
        color: area.containsMouse ? Theme.sel : "transparent"
        border { width: 1; color: area.containsMouse || strong ? Theme.primary : Theme.border }
        Text {
            id: label
            visible: !pill.icon
            anchors.centerIn: parent
            text: pill.text
            color: Theme.accent
            font { family: Theme.font; pixelSize: Theme.size.small }
        }
        Text {
            id: glyph
            visible: pill.icon !== ""
            anchors.centerIn: parent
            text: pill.icon ? Icons.g(pill.icon) : ""
            color: Theme.accent
            font { family: Icons.family; pixelSize: 14 }
        }
        MouseArea {
            id: area
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: pill.clicked()
        }
    }
}
