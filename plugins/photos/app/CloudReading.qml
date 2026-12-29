import QtQuick
import qs
import qs.kit
import "CloudWords.js" as CloudWords

// Settings, where another computer writes the cloud and this one only looks at it: whose it is, whether what is new comes by itself,
// how much room the opened originals may take, and the way out
Column {
    id: root
    required property QtObject c
    required property var cloud             // Cloud.qml
    signal detailsAsked()
    signal leavingAsked()
    signal done()                           // the keys back to the panel
    spacing: 22
    readonly property var s: cloud.reads ? cloud.status : null

    function key(e) {
        if (edited && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter)) save()
        else if (e.text === "s") toggle()
        else if (e.text === "x") leavingAsked()
        else if (e.text === "l") { limit.input.forceActiveFocus(); limit.input.selectAll() }
        else return false
        return true
    }
    function toggle() { cloud.set(["auto", s.auto ? "off" : "on"]) }
    // The field's whole gigabytes; one set in a terminal may be of megabytes, and stays until this is changed
    property string shown: ""
    readonly property bool edited: limit.text !== shown
    function show() { shown = s ? String(Math.max(1, Math.round(s.limit / 1e9))) : ""; limit.text = shown }
    function save() {
        if (!edited || !limit.ok) return
        cloud.set(["free", "--limit", limit.read + "GB"])
        shown = limit.text
    }
    onSChanged: if (!edited) show()
    Component.onCompleted: show()

    component Said: Text {
        width: parent.width; wrapMode: Text.Wrap
        textFormat: Text.PlainText
        font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim
    }

    Row {
        width: parent.width
        spacing: 12
        Column {
            width: parent.width - details.width - parent.spacing
            anchors.verticalCenter: parent.verticalCenter
            spacing: 3
            Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: root.cloud.writer + " writes this library"; font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.text }
            Text { width: parent.width; elide: Text.ElideMiddle; textFormat: Text.PlainText; text: root.s ? root.s.remote : ""; font.family: root.c.mono; font.pixelSize: Theme.size.small; color: root.c.dim }
        }
        AppButton { id: details; anchors.verticalCenter: parent.verticalCenter; c: root.c; label: "Details"; cap: "d"; onClicked: root.detailsAsked() }
    }
    Said { text: "This computer only looks at it: its photos are on the timeline here, and opening one gets it from the cloud. They can’t be moved or deleted here, and this computer’s own photos aren’t uploaded there." }
    Column {
        width: parent.width
        spacing: 8
        Row {
            spacing: 10
            AppCheck {
                id: auto
                c: root.c
                label: "Look for new photos by itself"
                on: !!root.s && root.s.auto
                // The click turned on itself: the setting is the truth from here on
                onToggled: { on = Qt.binding(() => !!root.s && root.s.auto); root.toggle() }
            }
            KeyCap { anchors.verticalCenter: parent.verticalCenter; c: root.c; keys: "s" }
        }
        Said { text: "Every " + CloudWords.every(root.s) + " minutes, whether Photos is open or not. It waits while the network is metered, as a phone’s is." }
    }
    Column {
        width: parent.width
        spacing: 8
        AppStepper {
            id: limit
            width: Math.min(parent.width, 220)
            c: root.c
            label: "Limit"; hint: "GB of opened photos here"; cap: "l"
            from: 1; to: 100000
            onAccepted: { root.done(); root.save() }
            onEscaped: { root.show(); root.done() }
        }
        AppButton {
            visible: root.edited && limit.ok
            c: root.c; strong: true
            label: "Set the Limit to " + limit.read + " GB"; cap: "⏎"
            onClicked: root.save()
        }
        Said { text: "An opened photo stays on this computer until others need its room." }
    }
    AppButton { c: root.c; large: true; quiet: true; glyph: "eye-off"; label: "Stop Looking at It…"; cap: "x"; onClicked: root.leavingAsked() }
}
