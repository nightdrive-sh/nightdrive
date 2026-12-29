import QtQuick
import qs
import qs.kit
import "CloudWords.js" as CloudWords

// Settings, once Photos Cloud is set up: whether new photos are uploaded by themselves, and whether the oldest originals leave this computer
// over a limit. A switch is saved as it is made, the limit by ⏎ or its button, never half typed; what lets more originals go
// asks first (removalAsked)
Column {
    id: root
    required property QtObject c
    required property var cloud             // Cloud.qml
    signal removalAsked(real limit)
    signal detailsAsked()
    signal done()                           // the keys back to the panel
    spacing: 22
    readonly property var s: cloud.on && !cloud.reads && !cloud.status.error ? cloud.status : null
    readonly property string notYet: s ? CloudWords.notYet(s) : ""
    readonly property alias field: limit

    function toggleAuto() { if (s) cloud.set(["auto", s.auto ? "off" : "on"]) }
    function toggleRemoval() {
        if (!s || notYet) return
        if (s.free) cloud.set(["free", "off"]); else removalAsked(asked())
    }
    // The limit there is, in the field's whole gigabytes: one set in a terminal may be of megabytes, and stays as it is
    property string shown: ""
    readonly property bool edited: limit.text !== shown
    function show() { shown = s ? String(Math.max(1, Math.round(s.limit / 1e9))) : ""; limit.text = shown }
    function asked() { return edited && limit.ok ? limit.read * 1e9 : s.limit }
    function saveLimit() {
        if (!s || !edited || !limit.ok) return
        if (s.free && asked() < s.limit) { removalAsked(asked()); return }
        cloud.set(["free", "--limit", limit.read + "GB"])
        saved()
    }
    function saved() { shown = limit.text }
    // What is being typed stays when the status comes anew
    onSChanged: if (!edited) show()
    Component.onCompleted: show()

    component Said: Text {
        width: parent.width; wrapMode: Text.Wrap
        textFormat: Text.PlainText
        font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim
    }
    component Choice: Row {
        id: choice
        property string label
        property string cap
        property bool on
        signal toggled()
        spacing: 10
        AppCheck {
            c: root.c
            label: choice.label
            on: choice.on
            // The click turned on itself: the setting is the truth from here on
            onToggled: { on = Qt.binding(() => choice.on); choice.toggled() }
        }
        KeyCap { anchors.verticalCenter: parent.verticalCenter; c: root.c; keys: choice.cap }
    }

    Row {
        width: parent.width
        spacing: 12
        Column {
            width: parent.width - details.width - parent.spacing
            anchors.verticalCenter: parent.verticalCenter
            spacing: 3
            Text { width: parent.width; elide: Text.ElideMiddle; textFormat: Text.PlainText; text: root.cloud.on ? root.cloud.status.remote : ""; font.family: root.c.mono; font.pixelSize: Theme.size.body; color: root.c.text }
            Said { text: root.cloud.state ? root.cloud.state.title + (root.cloud.state.note ? "  ·  " + root.cloud.state.note : "") : "" }
        }
        AppButton { id: details; anchors.verticalCenter: parent.verticalCenter; c: root.c; label: "Details"; cap: "d"; onClicked: root.detailsAsked() }
    }
    Column {
        visible: root.s !== null
        width: parent.width
        spacing: 8
        Choice { label: "Upload new photos by themselves"; cap: "s"; on: !!root.s && root.s.auto; onToggled: root.toggleAuto() }
        Said { text: "Looked for every " + CloudWords.every(root.s) + " minutes, whether Photos is open or not. They wait while the network is metered, as a phone’s is." }
    }
    Column {
        visible: root.s !== null
        width: parent.width
        spacing: 8
        Choice {
            label: "Make room on this computer"; cap: "r"
            on: !!root.s && root.s.free
            enabled: root.notYet === ""
            opacity: enabled ? 1 : 0.5
            onToggled: root.toggleRemoval()
        }
        Said { text: "When the originals here take more than the limit, the oldest are removed from this computer and are only in the cloud. They stay on the timeline, and opening one gets it back." }
        AppNote {
            width: parent.width
            c: root.c
            tone: root.c.primary; glyph: "info"; closable: false; selectable: true
            text: root.notYet
        }
        AppButton {
            visible: !!root.s && root.notYet !== "" && !!root.s.uploaded && root.cloud.now === null
            enabled: !root.cloud.busy
            c: root.c; large: true
            glyph: "cloud-check"; label: "Read the Cloud Back"; cap: "c"
            onClicked: root.cloud.start("verify")
        }
        Item { width: 1; height: 2 }
        AppStepper {
            id: limit
            width: Math.min(parent.width, 220)
            c: root.c
            label: "Limit"; hint: "GB of originals here"; cap: "l"
            from: 1; to: 100000
            onAccepted: { root.done(); root.saveLimit() }         // the question that may come has the keys then
            onEscaped: { root.show(); root.done() }
        }
        AppButton {
            visible: root.edited && limit.ok
            c: root.c; strong: true
            label: "Set the Limit to " + limit.read + " GB"; cap: "⏎"
            onClicked: root.saveLimit()
        }
        Said { visible: text !== ""; text: root.s ? CloudWords.stays(root.s) : "" }
    }
}
