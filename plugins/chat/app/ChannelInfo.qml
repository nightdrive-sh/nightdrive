import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Running.js" as Running

// A channel's details (Jari, #5182), opened by a click on its name at the top: the header shows the topic on one line
// only, so the whole of it is here, with the channel's name as the network has it, the network, and how many are
// there. A click anywhere else closes it. Laid over the conversation (fills it); the card sits at cardX, cardY.
// Running the channel without commands (#5205): Edit topic where one may set it (an operator, or a channel that isn't
// +t), and for an operator whether searches show it (+s, ChanServ's advice after REGISTER) and an invite. Each sends the
// line Running.js makes, as one typed would be.
Item {
    id: root
    readonly property bool ownsSwipe: true      // no going back under it (the kit's AppSwipeNav)
    required property QtObject c
    required property QtObject chat
    property var channel: null
    property bool open: false
    property real cardX: 0
    property real cardY: 0
    property real cardWidth: 480
    property bool meOp: false
    signal invite()                       // the window asks whom (its prompt)
    signal finished()                     // the topic saved or let be: the keys back to the field
    visible: open && channel !== null
    z: 10
    readonly property bool canTopic: !!channel && Running.canTopic(meOp, channel.modes)
    readonly property bool shownInSearches: !!channel && Running.visible(channel.modes)
    // The topic being edited: its field in place of the topic's text, ⏎ saves, Esc lets it be
    property bool editing: false
    onOpenChanged: if (!open) editing = false
    // Another channel, not the same one anew: every join or part there makes its object again (patchChannel)
    readonly property string channelId: channel ? channel.id : ""
    onChannelIdChanged: editing = false
    function editTopic() {
        if (!canTopic) return
        open = true; editing = true
        topicField.text = channel.topic || ""
        Qt.callLater(() => { topicField.input.forceActiveFocus(); topicField.input.selectAll() })
    }
    function saveTopic() {
        if ((topicField.text.trim()) !== (channel.topic || "").trim())
            chat.command(channel.id, Running.command("topic", channel.name, "", topicField.text))
        editing = false
        finished()
    }

    // On Libera ## names a topic channel with no project behind it (#5173): said, as the second hash looks like a typo
    readonly property string kind: channel && channel.name.startsWith("##")
        ? "Two hashes: a channel about a topic, not run by a project." : ""

    MouseArea { anchors.fill: parent; onClicked: { if (root.editing) root.finished(); root.open = false } }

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
                visible: !root.editing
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
            AppField {
                id: topicField
                visible: root.editing
                Layout.fillWidth: true
                Layout.topMargin: 12
                c: root.c
                label: "Topic"
                hint: "⏎ saves, Esc lets it be"
                onAccepted: root.saveTopic()
                onEscaped: { root.editing = false; root.finished() }
            }
            // An operator's: whether Find a channel and other apps' searches show it (+s hides it)
            AppCheck {
                visible: root.meOp && !root.editing
                Layout.topMargin: 14
                c: root.c
                label: "Visible in searches"
                on: root.shownInSearches
                onToggled: {
                    root.chat.command(root.channel.id, Running.command(on ? "visible" : "hidden", root.channel.name))
                    on = Qt.binding(() => root.shownInSearches)        // as the server has it, once it says
                }
            }
            RowLayout {
                visible: (root.canTopic || root.meOp) && !root.editing
                Layout.topMargin: 14
                spacing: 8
                AppButton {
                    visible: root.canTopic
                    c: root.c; glyph: "pencil"; label: "Edit topic"
                    onClicked: root.editTopic()
                }
                AppButton {
                    visible: root.meOp
                    c: root.c; glyph: "user-plus"; label: "Invite someone…"
                    onClicked: { root.open = false; root.invite() }
                }
            }
        }
    }
}
