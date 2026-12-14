import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The first start (#5147): the whole window, two steps, in a column centred in a wide window, its text to the left. First a nickname, how others see you; then places to begin,
// Nightdrive's own channel picked, a few more offered. No servers, no commands: what the real connection does behind
// it (a nickname's reservation, the network) stays out of sight.
Rectangle {
    id: root
    required property QtObject c
    required property QtObject chat
    signal done(string nick, var picks)
    color: c.bg
    property int stepAt: 0                      // 0 the nickname, 1 the places
    property var picks: chat.suggestions()
    property int current: 0
    readonly property alias nickField: field
    readonly property string nick: field.text.trim()
    // Letters first, then letters, digits, _ or -: what every network takes
    readonly property string problem: nick === "" ? "" : !/^[A-Za-z]/.test(nick) ? "Start with a letter."
        : !/^[A-Za-z][A-Za-z0-9_-]*$/.test(nick) ? "Letters, numbers, _ and - only: no spaces."
        : nick.length > 16 ? "At most 16 characters." : ""
    function focusNow() { if (stepAt === 0) field.input.forceActiveFocus(); else keys.forceActiveFocus() }
    function next() {
        if (nick === "" || problem !== "") return
        stepAt = 1
        Qt.callLater(focusNow)
    }
    function toggle(i) {
        const p = picks.slice()
        p[i] = Object.assign({}, p[i], { picked: !p[i].picked })
        picks = p
    }
    function finish() { done(nick, picks.filter(p => p.picked)) }

    Item {
        id: keys
        Keys.onPressed: e => {
            const k = e.key
            if (k === Qt.Key_Down || k === Qt.Key_J) root.current = Math.min(root.picks.length - 1, root.current + 1)
            else if (k === Qt.Key_Up || k === Qt.Key_K) root.current = Math.max(0, root.current - 1)
            else if (k === Qt.Key_Space || e.text === "s") root.toggle(root.current)
            else if (k === Qt.Key_Return || k === Qt.Key_Enter) root.finish()
            else if (k === Qt.Key_Escape || k === Qt.Key_Left || k === Qt.Key_H) { root.stepAt = 0; Qt.callLater(root.focusNow) }
            else return
            e.accepted = true
        }
    }

    // The app's name where every app has it, the sidebar's place (AppSidebar's title), not over the content
    AppTitle {
        z: 1
        x: root.c.compact ? 24 : 28
        y: (62 - height) / 2
        c: root.c
        text: "Chat"
        pixelSize: 19                   // the sidebar's (ChatSidebar.titleSize)
    }

    Flickable {
        anchors.fill: parent
        anchors.topMargin: 62           // the title's band (AppSidebar's header): nothing scrolls under the name
        contentHeight: Math.max(height, col.implicitHeight + 80)
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ColumnLayout {
            id: col
            width: Math.min(parent.width - 48, 520)
            x: (parent.width - width) / 2
            y: Math.max(16, (parent.height - implicitHeight) / 2 - 50)
            spacing: 0

            Text {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: root.stepAt === 0 ? "Welcome to Chat" : "Places to begin"
                font.family: root.c.font; font.pixelSize: root.c.titleSize; font.weight: Theme.weight.demibold
                font.letterSpacing: -0.4
                color: root.c.title
            }
            Text {
                Layout.fillWidth: true
                Layout.topMargin: 10
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: root.stepAt === 0
                    ? "Channels are open conversations, each about one thing. Anyone can join, read along and write. First, a name for you."
                    : "Pick a few to join. You can find more any time, and leave whenever you like."
                font.family: root.c.font; font.pixelSize: Theme.size.text
                lineHeight: 1.35
                color: root.c.dim
            }

            // Step 1: the nickname. Its own label, bolder than a panel's, and a field a size up: the one thing asked here.
            // That it can be changed later is a tip on the field's ? (Jari, 14.12.2026), not a line under it
            Text {
                visible: root.stepAt === 0
                Layout.topMargin: 30
                textFormat: Text.PlainText
                text: "Nickname"
                font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                color: root.c.title
            }
            AppField {
                id: field
                visible: root.stepAt === 0
                Layout.fillWidth: true
                Layout.topMargin: 8
                c: root.c
                frame.height: 44
                input.font.pixelSize: Theme.size.lead
                endRoom: 26
                onAccepted: root.next()
            }
            Item {
                parent: field.frame
                anchors.right: parent.right; anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                width: 26; height: 26
                Text {
                    anchors.centerIn: parent
                    text: Icons.g("circle-help"); font.family: Icons.familyLight; font.pixelSize: 17
                    color: helpHover.hovered ? root.c.dim : root.c.faint
                }
                HoverHandler { id: helpHover }
                Tip {
                    x: parent.width - width; y: -height - 8
                    c: root.c
                    text: "Choose a nickname for yourself. You can change it later."
                    hovered: helpHover.hovered
                }
            }
            Text {
                visible: root.stepAt === 0 && root.problem !== ""
                Layout.fillWidth: true
                Layout.topMargin: 8
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: root.problem
                font.family: root.c.font; font.pixelSize: Theme.size.small
                color: root.c.danger
            }
            AppButton {
                visible: root.stepAt === 0
                Layout.alignment: Qt.AlignRight
                Layout.topMargin: 24
                c: root.c; large: true; strong: true; label: "Continue"; cap: "⏎"
                enabled: root.nick !== "" && root.problem === ""
                onClicked: root.next()
            }

            // Step 2: the places, Nightdrive's own first and picked
            Repeater {
                model: root.stepAt === 1 ? root.picks : []
                AppRow {
                    id: pick
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    Layout.topMargin: index === 0 ? 26 : 4
                    implicitHeight: 60
                    c: root.c
                    selected: index === root.current
                    active: keys.activeFocus
                    TapHandler { onTapped: { root.current = pick.index; root.toggle(pick.index) } }
                    Rectangle {
                        id: box
                        x: 14; anchors.verticalCenter: parent.verticalCenter
                        width: 20; height: 20; radius: 6
                        color: pick.modelData.picked ? root.c.primary : "transparent"
                        border.color: pick.modelData.picked ? root.c.primary : root.c.line; border.width: 1.5
                        Text {
                            anchors.centerIn: parent
                            visible: pick.modelData.picked
                            text: Icons.g("check"); font.family: Icons.family; font.pixelSize: 13
                            color: root.c.solid
                        }
                    }
                    Column {
                        anchors.left: box.right; anchors.leftMargin: 14
                        anchors.right: count.left; anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 3
                        Text {
                            textFormat: Text.PlainText
                            text: pick.modelData.name
                            font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium
                            color: root.c.title
                        }
                        Text {
                            width: parent.width
                            elide: Text.ElideRight
                            textFormat: Text.PlainText
                            text: pick.modelData.why
                            font.family: root.c.font; font.pixelSize: Theme.size.body
                            color: root.c.dim
                        }
                    }
                    Text {
                        id: count
                        anchors.right: parent.right; anchors.rightMargin: 14
                        anchors.verticalCenter: parent.verticalCenter
                        textFormat: Text.PlainText
                        text: pick.modelData.people ? pick.modelData.people + " people" : ""
                        font.family: root.c.font; font.pixelSize: Theme.size.small
                        color: root.c.faint
                    }
                }
            }
            // Before the first connection, calmly: who sees this computer's address (#5149)
            Text {
                visible: root.stepAt === 1 && text !== ""
                Layout.fillWidth: true
                Layout.topMargin: 20
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: root.chat.addressNote
                font.family: root.c.font; font.pixelSize: Theme.size.small
                color: root.c.faint
            }
            RowLayout {
                visible: root.stepAt === 1
                Layout.fillWidth: true
                Layout.topMargin: 24
                spacing: 10
                AppButton {
                    c: root.c; large: true; quiet: true; label: "Back"; cap: "Esc"
                    onClicked: { root.stepAt = 0; Qt.callLater(root.focusNow) }
                }
                Item { Layout.fillWidth: true }
                AppButton {
                    readonly property int n: root.picks.filter(p => p.picked).length
                    c: root.c; large: true; strong: true; cap: "⏎"
                    label: n === 0 ? "Start without channels" : n === 1 ? "Join 1 channel" : "Join " + n + " channels"
                    onClicked: root.finish()
                }
            }
        }
    }
}
