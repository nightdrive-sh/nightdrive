import QtQuick

// The bottom bar's Ask Claude button (#3704), at its right end: Claude's robot (AskClaudeGlyph) and its name after it
// (#4945: Jari 10.12., the icon alone was small and anonymous for what is meant to be used all the time). With the bar
// showing it is where Ask Claude's state is (#3428):
// The name can be turned off (Settings › Ask Claude › Name in the bottom bar, AskClaudePrefs.showLabel): the robot alone
// then, its words only while it listens or works.
//   idle       the robot dim, as Inbox's mailbox is with nothing unread (#3790), its name in the text colour; both in
//              the accent colour, as the mailbox with mail, while its conversation is open or anything below goes on
//   listening  a dictation to Claude (⌘⌥ + the dictation key): the microphone's level (DictationMeter) comes between the
//              robot and its word, "Listening", as dictation's own card (DictationToast.qml)
//   working    "Working" in the name's place, the robot looking about and blinking
//   answered   (an answer you haven't seen: AskClaudeSession.unseen) the robot red, knocking with two small hops
//              now and then, as a session asking you does (SessionChip.qml)
// A click opens Ask Claude's conversation, or closes it, as Hyper Space does; the conversation then floats above the bar at
// its right end, its arrow pointing at this button (ToastStack.floating). While it is open, a click here lands on
// ToastStack's click catcher, which closes it: the same toggle. Where it is goes to AskClaudeSession (barButtonX,
// barButtonScreen), for that arrow and for DictationToast to leave a dictation to Claude to it.
// Files dragged onto it (from Files, Mail, anywhere) go with the next question, as dropped on the card (#4999): it
// lights up while they hover, and the drop opens the conversation with them by the field. A drag of text isn't taken.
Rectangle {
    id: btn
    required property var bar             // SessionsBar: its screen and whether it shows
    required property bool shows          // Settings › Bottom bar › Ask Claude; off, the top bar's robot has it all

    // --- Tunables ---
    readonly property int pad: 9
    readonly property int iconW: 19
    readonly property int labelGap: 7
    readonly property int resizeMs: 260
    readonly property int hopEvery: 6000  // as SessionChip's asking hop
    readonly property int hopHeight: 3

    readonly property bool listening: AskClaudeSession.listening && AskClaudeSession.dictation !== null
    readonly property bool working: AskClaudeSession.busy && !listening
    readonly property bool answered: AskClaudeSession.unseen && !working && !listening
    readonly property bool idle: !listening && !working && !answered && !AskClaudeSession.toastViewing

    readonly property bool labelled: listening || working || AskClaudePrefs.showLabel
    width: pad + iconW + (listening ? labelGap + meter.width : 0) + (labelled ? labelGap + label.implicitWidth : 0) + pad
    Behavior on width { NumberAnimation { duration: btn.resizeMs; easing.type: Easing.OutCubic } }
    radius: 6
    // Active while its conversation is open, as a bar button is while its menu is (the workspace's highlight)
    color: AskClaudeSession.toastViewing ? Theme.sel : area.containsMouse || drop.containsDrag ? Theme.hover : "transparent"
    border { width: drop.containsDrag ? 1.5 : 0; color: Theme.accent }   // as the top bar's icon taking a drop (BarModule)
    clip: true

    AskClaudeGlyph {
        id: glyph
        // A pixel under the middle: with the glyph's own lift alone it looked high here (Jari 14.12.)
        anchors { left: parent.left; leftMargin: btn.pad; verticalCenter: parent.verticalCenter; verticalCenterOffset: 1 }
        size: btn.iconW
        // As Inbox's mailbox beside it: Theme.dim with nothing going on, so the bar's eye goes to what does (#3790)
        color: btn.answered ? Theme.danger : btn.idle ? Theme.dim : Theme.accent
        running: btn.working && btn.bar.visible
        transform: Translate { id: lift }
        // The knock: two quick hops, then a rest
        SequentialAnimation {
            running: btn.answered && btn.bar.visible
            loops: Animation.Infinite
            NumberAnimation { target: lift; property: "y"; to: -btn.hopHeight; duration: 120; easing.type: Easing.OutQuad }
            NumberAnimation { target: lift; property: "y"; to: 0; duration: 140; easing.type: Easing.InQuad }
            NumberAnimation { target: lift; property: "y"; to: -btn.hopHeight; duration: 120; easing.type: Easing.OutQuad }
            NumberAnimation { target: lift; property: "y"; to: 0; duration: 220; easing.type: Easing.OutBounce }
            PauseAnimation { duration: btn.hopEvery - 600 }
            onRunningChanged: if (!running) lift.y = 0
        }
    }
    // The microphone's level while it listens; only then, as its Dictation comes from Ask Claude's toast
    Loader {
        id: meter
        anchors { left: glyph.right; leftMargin: btn.labelGap; verticalCenter: parent.verticalCenter }
        active: btn.listening
        width: active ? implicitWidth : 0
        sourceComponent: DictationMeter {
            dictation: AskClaudeSession.dictation
            running: btn.bar.visible
            cols: 10
            barHeight: 14
        }
    }
    Text {
        id: label
        anchors { left: btn.listening ? meter.right : glyph.right; leftMargin: btn.labelGap; verticalCenter: parent.verticalCenter }
        // Listening as dictation's own card says it (DictationIndicator.qml); Working quieter; else its name, as the
        // sessions' chips beside it have theirs
        text: btn.listening ? "LISTENING" : btn.working ? "Working" : "Ask Claude"
        opacity: btn.labelled ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: btn.resizeMs } }
        color: btn.listening ? Theme.primary : btn.working ? Theme.dim : btn.idle ? Theme.text : Theme.accent
        font {
            family: Theme.font
            pixelSize: btn.listening ? 10 : Theme.size.body   // as the sessions' names
            letterSpacing: btn.listening ? 0.6 : 0
            weight: btn.listening || btn.working ? Theme.weight.normal : Theme.weight.medium
        }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            if (AskClaudeSession.toastViewing) AskClaudeSession.hideRequested()
            else AskClaudeSession.showRequested("", false)
        }
    }

    DropArea {
        id: drop
        anchors.fill: parent
        keys: ["text/uri-list"]
        // Only files: a browser's link comes as text/uri-list too
        onEntered: d => { if (!Array.from(d.urls, u => u.toString()).some(u => u.startsWith("file:///"))) d.accepted = false }
        onDropped: d => {
            const paths = Array.from(d.urls, u => u.toString()).filter(u => u.startsWith("file:///"))
                          .map(u => decodeURIComponent(u.slice(7)))
            if (!paths.length) return
            AskClaudeSession.filesDropped(paths)
            d.acceptProposedAction()
        }
    }

    // The robot's centre in screen coordinates (it sits right in the bar, which spans its screen): the arrow points
    // at the robot, which stays put at the button's left as the button widens
    readonly property real centreX: bar.visible && shows ? x + pad + iconW / 2 : -1
    Binding { target: AskClaudeSession; property: "barButtonX"; value: btn.centreX }
    Binding {
        target: AskClaudeSession; property: "barButtonScreen"
        value: btn.bar.visible && btn.shows && btn.bar.screen ? btn.bar.screen.name : ""
    }
}
