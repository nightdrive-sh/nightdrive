import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// A channel's details (Jari, #5182), opened by a click on its name at the top: the header shows the topic on one line
// only, so the whole of it is here, with the channel's name as the network has it, the network, and how many are
// there. A click anywhere else closes it. Laid over the conversation (fills it); the card sits at cardX, cardY.
Item {
    id: root
    required property QtObject c
    required property QtObject chat
    property var channel: null
    property bool open: false
    property real cardX: 0
    property real cardY: 0
    property real cardWidth: 480
    visible: open && channel !== null
    z: 10

    // On Libera ## names a topic channel with no project behind it (#5173): said, as the second hash looks like a typo
    readonly property string kind: channel && channel.name.startsWith("##")
        ? "Two hashes: a channel about a topic, not run by a project." : ""

    MouseArea { anchors.fill: parent; onClicked: root.open = false }

    AppFloatCard {
        id: card
        c: root.c
        x: root.cardX; y: root.cardY
        width: root.cardWidth
        height: col.implicitHeight + 32
        MouseArea { anchors.fill: parent }        // a click on the card stays on it
        ColumnLayout {
            id: col
            x: 18; y: 16
            width: parent.width - 36
            spacing: 0
            Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                elide: Text.ElideRight
                text: root.channel ? root.channel.name : ""
                font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
                color: root.c.title
            }
            Text {
                Layout.fillWidth: true
                Layout.topMargin: 4
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                text: !root.channel ? "" : "On " + root.channel.networkName
                    + (root.channel.people ? " · " + root.channel.people.toLocaleString(Qt.locale(), "f", 0) + " people" : "")
                font.family: root.c.font; font.pixelSize: Theme.size.body
                color: root.c.dim
            }
            Text {
                visible: root.kind !== ""
                Layout.fillWidth: true
                Layout.topMargin: 4
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                text: root.kind
                font.family: root.c.font; font.pixelSize: Theme.size.body
                color: root.c.dim
            }
            // The topic: the channel's own words, as plain text that can be selected (a link in it is copied from here)
            TextEdit {
                Layout.fillWidth: true
                Layout.topMargin: 12
                readOnly: true; selectByMouse: true
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.Wrap
                text: root.channel && root.channel.topic ? root.channel.topic : "No topic."
                font.family: root.c.font; font.pixelSize: Theme.size.text
                color: root.channel && root.channel.topic ? root.c.body : root.c.faint
                selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
            }
        }
    }
}
