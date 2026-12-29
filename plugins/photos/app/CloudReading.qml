import QtQuick
import qs
import qs.kit
import "CloudWords.js" as CloudWords

// Settings' Photos Cloud where another computer writes the cloud and this one only looks at it: whose it is, whether what is new shows
// automatically, and the way out. How much room its opened photos may take is on CloudRoom's page
AppSettingsSection {
    id: root
    required property var cloud             // Cloud.qml
    signal detailsAsked()
    signal leavingAsked()
    title: "Another computer’s library"
    readonly property var s: cloud.reads ? cloud.status : null
    readonly property var state: cloud.state

    function key(e) {
        if (e.text === "d") detailsAsked()
        else if (e.text === "s") toggle()
        else if (e.text === "x") leavingAsked()
        else return false
        return true
    }
    function toggle() { cloud.set(["auto", s.auto ? "off" : "on"]) }

    AppSettingsRow {
        c: root.c
        glyph: root.state ? root.state.glyph : "cloud"; tone: root.state ? root.state.tone : ""
        title: root.cloud.writer + " writes this library"
        note: !root.state || !root.s ? "" : root.state.tone ? root.state.more : root.state.part !== undefined ? root.state.title : CloudWords.photos(root.s.cloud.count) + " in " + CloudWords.where(root.s)
        part: root.state ? root.state.part : undefined
        AppButton { c: root.c; label: "Details"; cap: "d"; onClicked: root.detailsAsked() }
    }
    AppSettingsRow {
        c: root.c
        glyph: "refresh-cw"; title: "Look for new photos automatically"; note: "Every " + CloudWords.every(root.s) + " minutes, but not on mobile data"
        AppSettingsSwitch { c: root.c; cap: "s"; on: !!root.s && root.s.auto; onToggled: root.toggle() }
    }
    AppSettingsRow {
        c: root.c
        glyph: "eye"; title: "This computer only looks at it"; note: "You can’t move or delete its photos here. This computer’s own photos are not uploaded."
        AppButton { c: root.c; label: "Stop…"; cap: "x"; onClicked: root.leavingAsked() }
    }
}
