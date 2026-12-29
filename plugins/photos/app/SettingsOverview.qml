import QtQuick
import qs
import qs.kit
import "SettingsWords.js" as SettingsWords

// Settings' first page: how all of it stands in one large line, with what the user can do when it needs them; how much is where, in large
// numbers that open their pages; and the same as bars, the cloud's and this computer's on one scale
Column {
    id: root
    required property QtObject c
    required property var cloud             // Cloud.qml
    required property var icloud            // ICloud.qml
    required property int count             // the timeline's photos
    required property var day               // day(seconds): when, in a sentence
    signal picked(string page)
    signal detailsAsked()
    signal signInAsked()
    spacing: 18
    // Another computer's library gets its photos from iCloud there
    readonly property var apple: cloud.reads ? null : icloud.state
    readonly property var first: SettingsWords.first(cloud.status, cloud.state, icloud.stands, apple, day)
    readonly property var bars: SettingsWords.bars(cloud.status, cloud.state ? cloud.state.tone : "")

    function key(e) {
        for (const b of [details, signIn]) if (b.visible && e.text === b.cap) { b.clicked(); return true }
        return false
    }
    AppSettingsLead {
        c: root.c
        glyph: root.first.glyph; tone: root.first.tone; title: root.first.title; text: root.first.text; part: root.first.part
        AppButton { id: details; visible: root.first.page === "cloud" && root.first.tone !== ""; c: root.c; label: "Details"; cap: "d"; onClicked: root.detailsAsked() }
        AppButton { id: signIn; visible: root.first.page === "icloud" && root.icloud.again; c: root.c; strong: true; label: "Sign In…"; cap: "i"; onClicked: root.signInAsked() }
    }
    AppSettingsNumbers { c: root.c; tiles: SettingsWords.tiles(root.cloud.status, root.cloud.state, root.icloud.stands, root.apple, root.icloud.again, root.count, root.day); onPicked: page => root.picked(page) }
    AppSettingsSection {
        visible: root.bars !== null
        c: root.c; title: "Storage"
        Item { width: 1; height: 6 }
        AppSettingsBars { width: parent.width; c: root.c; bars: root.bars }
    }
}
