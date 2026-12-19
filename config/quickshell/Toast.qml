import QtQuick

// One toast card, shown in ToastStack below the top bar: a dark card without a border, which stands out from the bar
// and windows by itself. Osd (volume, brightness …), DictationToast and the others are its contents; a change of size
// while it's shown animates instead of jumping. It appears and goes at once, without a fade (the user's choice, #1911).
// (Ask Claude was one, grown out of the dictation's card, until it got a surface of its own: AskClaudeStack, #5486.)
Rectangle {
    id: toast
    property bool shown: false
    property real cardWidth: 280
    property real cardHeight: 48
    // Answered with keys (HoldCard): ToastStack gives the keyboard to this card, and a click beside it is its
    // outsideClicked rather than one in the window under it
    property bool takesKeys: false
    signal outsideClicked()
    // Clicked (an alarm's card, cleaning mode's countdown): only the card takes the click
    property bool clickable: false
    signal tapped()
    default property alias content: body.data

    // Column lays the cards out from the top; each one centres itself in the stack's width
    anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
    visible: shown
    width: cardWidth
    height: cardHeight
    radius: 10
    color: Theme.bg
    clip: true

    // Only while shown: a card that appears takes its new size at once rather than growing from its last one
    Behavior on width { enabled: toast.shown; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
    Behavior on height { enabled: toast.shown; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }

    // A click on the card isn't one beside it: ToastStack's catcher is under the cards
    MouseArea {
        anchors.fill: parent
        enabled: toast.takesKeys || toast.clickable
        cursorShape: toast.takesKeys ? Qt.ArrowCursor : Qt.PointingHandCursor
        onClicked: if (!toast.takesKeys) toast.tapped()
    }

    Item {
        id: body
        anchors.fill: parent
    }
}
