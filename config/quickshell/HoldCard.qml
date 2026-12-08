import QtQuick
import Quickshell

// A request a rule holds (config/signals/holds.py, Dashboard #3753): "before I put the computer to sleep, remind me to
// put the phone on the charger". Sleep (or Lock, Shut down…) was pressed, a rule's hold stopped it, and this card on
// the main screen shows the rule's text with Cancel and the action itself. Enter or the button goes on, Esc cancels;
// after `seconds` (a minute) it goes on by itself, as the bus does: a held request never keeps the computer awake.
// It takes the keyboard while shown, as the Power dialog it follows did.
// The bus tells it all (SignalSocket: request.held, request.decided), and it answers there ({"op": "decide"}); a card
// that comes up while one is held asks for it ({"op": "held"}). While this card is connected the bus may hold a
// request at all: with no card up a hold goes at once and its text comes as a reminder instead.
Toast {
    id: card
    property var hold: null                  // {id, topic, text, labels, seconds, by} from request.held
    property int secondsLeft: 0                    // seconds before it goes by itself
    readonly property string action: hold ? hold.topic.replace(/\.request$/, "") : ""
    readonly property var verbs: ({ sleep: "Sleep", lock: "Lock", logout: "Log out", restart: "Restart",
                                    shutdown: "Shut down" })
    readonly property var befores: ({ sleep: "Before the computer sleeps", lock: "Before locking",
                                      logout: "Before logging out", restart: "Before restarting",
                                      shutdown: "Before shutting down" })
    cardWidth: 480
    cardHeight: body.implicitHeight + 36
    shown: hold !== null
    takesKeys: shown
    clickable: shown
    border { width: 1; color: Theme.primary }

    function show(h) {
        hold = h
        secondsLeft = Math.max(1, h.seconds || 60)
        Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/sounds", "play", "urgent"])
    }
    function answer(a) {
        if (!hold) return
        bus.send({ op: "decide", id: hold.id, answer: a })
        hold = null
    }
    onShownChanged: if (shown) keys.forceActiveFocus()

    SignalSocket {
        id: bus
        patterns: ["request.held", "request.decided"]
        shows: ["hold"]
        onReady: send({ op: "held" })
        onMessage: msg => {
            if (msg.t === "request.held") card.show(msg.data)
            else if (msg.t === "request.decided") { if (card.hold && msg.data.id === card.hold.id) card.hold = null }
            else if (msg.ok && msg.held && msg.held.length && !card.hold) card.show(msg.held[msg.held.length - 1])
        }
    }

    Timer {
        interval: 1000
        repeat: true
        running: card.shown
        onTriggered: if (--card.secondsLeft <= 0) card.answer("go")
    }

    Item {
        id: keys
        focus: true
        Keys.onPressed: e => {
            if (e.key === Qt.Key_Escape) card.answer("cancel")
            else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) card.answer("go")
            else return
            e.accepted = true
        }
    }

    Column {
        id: body
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 18 }
        spacing: 12

        Row {
            spacing: 12
            Text {
                text: Icons.g("alarm-clock")
                font { family: Icons.family; pixelSize: 20 }
                color: Theme.accent
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: card.befores[card.action] || "Before it happens"
                color: Theme.dim
                font { family: Theme.font; pixelSize: Theme.size.small }
                anchors.verticalCenter: parent.verticalCenter
            }
        }
        Text {
            width: parent.width
            text: card.hold ? card.hold.text : ""
            textFormat: Text.PlainText   // outside data: an <img> would be fetched (#4758)
            color: Theme.text
            wrapMode: Text.Wrap
            maximumLineCount: 8
            elide: Text.ElideRight
            font { family: Theme.font; pixelSize: Theme.size.lead }
        }
        Item {
            width: parent.width
            height: 30
            Text {
                anchors { left: parent.left; verticalCenter: parent.verticalCenter }
                text: (card.verbs[card.action] || "Goes on") + " in " + card.secondsLeft + " s"
                color: Theme.dim
                font { family: Theme.font; pixelSize: Theme.size.caption }
            }
            Row {
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                spacing: 8
                Repeater {
                    model: [{ label: "Cancel", answer: "cancel", main: false },
                            { label: card.verbs[card.action] || "Continue", answer: "go", main: true }]
                    Rectangle {
                        id: btn
                        required property var modelData
                        width: label.implicitWidth + 28
                        height: 30
                        radius: 15
                        color: modelData.main || area.containsMouse ? Theme.sel : "transparent"
                        border { width: 1; color: modelData.main || area.containsMouse ? Theme.primary : Theme.border }
                        Text {
                            id: label
                            anchors.centerIn: parent
                            text: btn.modelData.label
                            color: Theme.accent
                            font { family: Theme.font; pixelSize: Theme.size.small }
                        }
                        MouseArea {
                            id: area
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: card.answer(btn.modelData.answer)
                        }
                    }
                }
            }
        }
    }
}
