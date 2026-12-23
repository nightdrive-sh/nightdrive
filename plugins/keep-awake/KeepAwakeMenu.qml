import QtQuick
import Quickshell
import qs

// Keep Awake: keep the computer awake (no screensaver, lock, screen-off or lid sleep) until turned off or for a few
// hours, and when it goes back to the usual idle times. KeepAwakeState.qml reads and sets it (bin/keep-awake).
Column {
    id: m
    width: parent ? parent.width : 320
    spacing: 8
    signal close()

    property real now: Date.now()    // ticks, so the times below stay current while the menu is open

    KeepAwakeState { id: awake; onChanged: m.now = Date.now() }
    Component.onCompleted: awake.read()
    Timer { interval: 15000; repeat: true; running: true; onTriggered: { m.now = Date.now(); awake.read() } }

    MenuHeader {
        width: parent.width
        title: "Keep Awake"
        showToggle: true
        checked: awake.on
        onToggled: awake.toggle()
    }
    // The cup is lit then too, with the switch off: the switch is the user's own
    MenuNote { text: awake.heldText }

    Column {
        width: parent.width
        spacing: 2
        Repeater {
            model: awake.choices
            delegate: MenuRow {
                required property var modelData
                readonly property bool cur: awake.current(modelData)
                width: m.width
                icon: modelData.min ? "timer" : "infinity"
                label: modelData.label
                detail: awake.ends(modelData, m.now)
                active: cur
                checkIcon: cur ? "check" : ""
                onClicked: awake.pick(modelData.min)
            }
        }
    }
}
