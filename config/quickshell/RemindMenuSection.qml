import QtQuick
import Quickshell

// The Notifications menu's Reminders, first above the notifications (#4271, #3618): each reminder that came and isn't
// yet Done (RemindOpen.qml), its message, when it came (and when it comes back after a close), and Later and Done
// in the banner's order (RemindRow.qml), and Make a task with the Tasks plugin on (#4273).
// Later opens its three choices on the row (15 min, 1 h, tomorrow 9:00), as the banner's. A card in the menu's look
// (NotificationsMenu.qml: bare, its own background); keyboard navigation (⌘⇧Space) reaches every button.
Column {
    id: s
    property real bgOpacity: 0.85
    property string laterOpen: ""            // the row whose Later choices are open
    readonly property int pad: 14

    visible: RemindOpen.count > 0
    width: parent ? parent.width : 300
    spacing: 10

    // A small round-ended button, as the menu's Clear
    component Pill: Rectangle {
        id: p
        property string label: ""
        property bool on: false              // lit while its choices are open
        property bool navSelected: false
        readonly property bool navEnabled: visible
        function navActivate() { clicked() }
        signal clicked()
        readonly property bool lit: on || navSelected || area.containsMouse && !MenuPointer.pointerAway
        width: t.implicitWidth + 18; height: 22; radius: 11
        color: lit ? Theme.sel : "transparent"
        border { width: 1; color: lit ? Theme.primary : Theme.border }
        Text {
            id: t
            anchors.centerIn: parent
            text: p.label
            color: p.lit ? Theme.accent : Theme.dim
            font { family: Theme.font; pixelSize: Theme.px(9); letterSpacing: 0.8 }
        }
        MouseArea {
            id: area
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: p.clicked()
        }
    }

    Rectangle {   // the section's title, as the menu's Needs you and Earlier
        width: title.implicitWidth + 16; height: 18; radius: 9
        color: Qt.rgba(Theme.bg.r, Theme.bg.g, Theme.bg.b, s.bgOpacity)
        Text {
            id: title
            anchors.centerIn: parent
            text: "REMINDERS"
            color: Theme.dim
            font { family: Theme.font; pixelSize: Theme.px(9); letterSpacing: 1.2 }
        }
    }

    Rectangle {
        width: parent.width
        height: list.implicitHeight + 8
        radius: 4
        color: Qt.rgba(Theme.bg.r, Theme.bg.g, Theme.bg.b, s.bgOpacity)
        border { width: 1; color: Theme.primary }   // as the banner: it reads as an alarm, not a notification
        Column {
            id: list
            y: 4
            width: parent.width
            Repeater {
                model: RemindOpen.rows
                Item {
                    id: row
                    required property var modelData
                    required property int index
                    readonly property bool choosing: s.laterOpen === modelData.id
                    width: list.width
                    height: body.implicitHeight + 20

                    Rectangle {   // a line between rows
                        visible: row.index > 0
                        anchors { left: parent.left; right: parent.right; leftMargin: s.pad; rightMargin: s.pad }
                        height: 1
                        color: Theme.border
                    }
                    Text {
                        id: ico
                        x: s.pad; y: 12
                        text: Icons.g("alarm-clock")
                        font { family: Icons.family; pixelSize: 18 }
                        color: Theme.accent
                    }
                    Column {
                        id: body
                        anchors { left: ico.right; leftMargin: 12; right: parent.right; rightMargin: s.pad }
                        y: 10
                        spacing: 4
                        Text {
                            width: parent.width
                            text: row.modelData.message
                            textFormat: Text.PlainText
                            color: Theme.text
                            wrapMode: Text.Wrap
                            maximumLineCount: 3
                            elide: Text.ElideRight
                            font { family: Theme.font; pixelSize: Theme.size.text }
                        }
                        Text {   // why it came then (missed, on arriving at work), when it came, when it comes back
                            width: parent.width
                            text: [row.modelData.note, RemindOpen.whenText(row.modelData)].filter(x => x).join(" · ")
                            textFormat: Text.PlainText
                            color: Theme.dim
                            elide: Text.ElideRight
                            font { family: Theme.font; pixelSize: Theme.size.caption }
                        }
                        Item { width: 1; height: 2 }
                        Row {
                            spacing: 6
                            Pill {
                                label: "LATER"
                                on: row.choosing
                                onClicked: s.laterOpen = row.choosing ? "" : row.modelData.id
                            }
                            Pill { label: "DONE"; onClicked: { s.laterOpen = ""; RemindOpen.done(row.modelData.id) } }
                            Pill {   // Tasks on only (#4273): a task due today, and the reminder Done
                                visible: RemindOpen.tasksOn
                                label: "MAKE A TASK"
                                onClicked: { s.laterOpen = ""; RemindOpen.makeTask(row.modelData.id, row.modelData.message) }
                            }
                        }
                        Row {
                            visible: row.choosing
                            spacing: 6
                            Repeater {
                                model: RemindOpen.laterChoices
                                Pill {
                                    required property var modelData
                                    label: modelData.label.toUpperCase()
                                    onClicked: { s.laterOpen = ""; RemindOpen.later(row.modelData.id, modelData.arg) }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
