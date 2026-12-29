import QtQuick
import qs
import qs.kit
import "CloudWords.js" as CloudWords

// Settings' Photos Cloud, once it is set up here: how it stands, and whether new photos are uploaded automatically
AppSettingsSection {
    id: root
    required property var cloud             // Cloud.qml
    signal detailsAsked()
    title: "Uploads"
    readonly property var s: cloud.on && !cloud.reads && !cloud.status.error ? cloud.status : null
    readonly property var state: cloud.state

    function key(e) {
        if (e.text === "d") detailsAsked()
        else if (e.text === "s" && s) toggle()
        else return false
        return true
    }
    function toggle() { cloud.set(["auto", s.auto ? "off" : "on"]) }

    AppSettingsRow {
        c: root.c
        glyph: root.state ? root.state.glyph : "cloud"; tone: root.state ? root.state.tone : ""
        title: root.state ? root.state.title : ""
        // Well, it says what is where; else what is the matter, or how far it is
        note: !root.state ? "" : root.state.tone ? root.state.more : root.state.part !== undefined || !root.s || root.s.waiting.count ? root.state.note
            : CloudWords.files(root.s.cloud.count) + " in your " + CloudWords.where(root.s)
        part: root.state ? root.state.part : undefined
        AppButton { c: root.c; label: "Details"; cap: "d"; onClicked: root.detailsAsked() }
    }
    AppSettingsRow {
        visible: root.s !== null
        c: root.c
        glyph: "cloud-upload"; title: "Upload new photos automatically"; note: "Every " + CloudWords.every(root.s) + " minutes, but not on mobile data"
        AppSettingsSwitch { c: root.c; cap: "s"; on: !!root.s && root.s.auto; onToggled: root.toggle() }
    }
}
