import QtQuick
import Quickshell
import qs.kit

// Alarms (config/signals/alarms.py, Dashboard #3754): what a notification isn't enough for, "when Matti replies, alarm
// me". A big card at the top of the main screen, one row per alarm, newest at the bottom, each with Acknowledge, and a
// sound every REPEAT ms (hypr/scripts/sounds alarm) until all are acknowledged. Do not disturb doesn't hold it back: the
// user asked for an alarm. It doesn't take the keyboard, as it comes by itself while one may be typing.
// The bus tells it all (SignalSocket: alarm.raised, alarm.acked, and the alarms up when it connects: under the lock or
// after a restart they are there once the screen can be seen; the sound plays under the lock too), and it acknowledges
// there ({"op": "ack"}), so `nightdrive alarm ack` or Claude closes it as well.
Toast {
    id: card
    property var alarms: []                 // [{id, title, text, rule, label, at}], oldest first
    readonly property int repeatMs: 20000   // alarms.REPEAT_S
    cardWidth: 560
    cardHeight: rows.implicitHeight + 8
    shown: alarms.length > 0
    clickable: true
    border { width: 2; color: Theme.danger }
    radius: 14      // the kit's card, as ClaudeConfirm's (#4917)

    // The apps' look, for the buttons and the lines between alarms: the kit's AppButton, as the other cards (#4975).
    // No caps on them: the card takes no keyboard, so no key answers it
    AppLook { id: look }

    function add(a) {
        alarms = alarms.filter(x => x.id !== a.id).concat([a])
        ring.restart()
        card.sound()
    }
    function drop(id) { alarms = alarms.filter(x => x.id !== id) }
    function ack(id) {
        bus.send({ op: "ack", id: id, by: "card" })
        if (id === "all") alarms = []
        else drop(id)
    }
    function sound() {
        Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/sounds", "alarm"])
    }
    // The region's time (Settings › Region): 7:30 AM in the US
    function clock(at) { return Regional.format(new Date(at * 1000), "time") }

    SignalSocket {
        id: bus
        patterns: ["alarm.*"]
        shows: ["alarm"]
        onReady: send({ op: "alarms" })
        onMessage: msg => {
            if (msg.t === "alarm.raised") card.add(msg.data)
            else if (msg.t === "alarm.acked") card.drop(msg.data.id)
            else if (msg.ok && msg.alarms) {
                card.alarms = msg.alarms
                if (msg.alarms.length) card.sound()
            }
        }
    }

    Timer {
        id: ring
        interval: card.repeatMs
        repeat: true
        running: card.shown
        onTriggered: card.sound()
    }

    Column {
        id: rows
        anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: 4 }
        Repeater {
            model: card.alarms
            Item {
                id: row
                required property var modelData
                required property int index
                width: card.width
                height: Math.max(76, info.implicitHeight + 32)
                Rectangle {     // between alarms
                    visible: row.index > 0
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 18; topMargin: 0 }
                    height: 1
                    color: look.divider
                }
                Text {
                    id: ico
                    anchors { left: parent.left; leftMargin: 20; verticalCenter: parent.verticalCenter }
                    text: Icons.g("bell-ring")
                    font { family: Icons.family; pixelSize: 28 }
                    color: Theme.danger
                    SequentialAnimation on opacity {     // a slow pulse: it's waiting for you
                        loops: Animation.Infinite
                        running: card.shown
                        NumberAnimation { to: 0.35; duration: 700; easing.type: Easing.InOutSine }
                        NumberAnimation { to: 1; duration: 700; easing.type: Easing.InOutSine }
                    }
                }
                Column {
                    id: info
                    anchors { left: ico.right; leftMargin: 16; right: btn.left; rightMargin: 14; verticalCenter: parent.verticalCenter }
                    spacing: 4
                    Text {
                        width: parent.width
                        text: row.modelData.title
                        textFormat: Text.PlainText   // outside data: an <img> would be fetched (#4758)
                        color: Theme.title
                        elide: Text.ElideRight
                        font { family: Theme.font; pixelSize: Theme.px(18) }
                    }
                    Text {
                        width: parent.width
                        visible: text !== ""
                        text: row.modelData.text
                        textFormat: Text.PlainText   // outside data: an <img> would be fetched (#4758)
                        color: Theme.text
                        wrapMode: Text.Wrap
                        maximumLineCount: 2
                        elide: Text.ElideRight
                        font { family: Theme.font; pixelSize: Theme.size.text }
                    }
                    Text {
                        width: parent.width
                        text: card.clock(row.modelData.at) + (row.modelData.rule ? "  ·  rule " + (row.modelData.label || row.modelData.rule) : "")
                        color: Theme.dim
                        elide: Text.ElideRight
                        font { family: Theme.font; pixelSize: Theme.size.caption }
                    }
                }
                AppButton {
                    id: btn
                    anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter }
                    c: look; large: true; strong: true
                    glyph: "check"; label: "Acknowledge"
                    onClicked: card.ack(row.modelData.id)
                }
            }
        }
        Item {
            visible: card.alarms.length > 1
            width: card.width
            height: 52
            AppButton {
                anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter }
                c: look; large: true
                glyph: "check-check"; label: "Acknowledge all"
                onClicked: card.ack("all")
            }
        }
    }
}
