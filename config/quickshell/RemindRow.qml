import QtQuick
import qs.kit as Kit

// One reminder in RemindToast's card (#4269): its icon, message and note, and Done and Later. Later opens a small menu
// of three in the row's own place (15 min, 1 h, Tomorrow 9:00, and ‹ back; and Make a task with Tasks on, #4273): the toast surface takes clicks only on the
// card (ToastStack's mask), so a popup beside it couldn't be clicked. The row only says what was picked; RemindToast
// runs `remind` and takes it away. Its buttons are the kit's (#4975): Done the strong one, Later's three times one
// AppSegments with none picked, so they read as one choice. No caps: the card takes no keyboard. No tips either, as the
// toast clips what goes past its card.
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

    Kit.AppLook { id: look }
    Row {
        id: buttons
        anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
        spacing: 6
        Kit.AppButton { visible: !row.choosing; c: look; glyph: "clock"; label: "Later"; onClicked: row.choosing = true }
        Kit.AppButton { visible: !row.choosing; c: look; strong: true; glyph: "check"; label: "Done"; onClicked: row.done() }
        Kit.AppButton { visible: row.choosing; c: look; quiet: true; glyph: "chevron-left"; label: ""; onClicked: row.choosing = false }
        Kit.AppSegments {
            visible: row.choosing
            c: look
            current: -1                  // none picked: a click acts at once
            radius: height / 2           // a pill, as the buttons beside it (small, it is rounded 7)
            options: [{ label: "15 min" }, { label: "1 h" }, { label: "Tomorrow 9:00" }]
            onPicked: i => row.later(["15", "60", "tomorrow"][i])
        }
        Kit.AppButton {
            visible: row.choosing && RemindOpen.tasksOn
            c: look; glyph: "list-plus"; label: "Make a task"
            onClicked: row.makeTask()
        }
    }
}
