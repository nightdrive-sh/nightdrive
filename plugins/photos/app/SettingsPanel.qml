import QtQuick
import qs
import qs.kit

// Photos' settings (⌘,, the gear by the sidebar's title, `photos settings`): Photos Cloud, set up here (CloudPlace) or as it is
// (CloudSettings), or as this computer only looks at it (CloudReading); and, on a page of its own, new photos from iCloud (ICloudSettings)
AppPanel {
    id: root
    required property var cloud             // Cloud.qml
    required property var icloud            // ICloud.qml
    property string tab: "cloud"           // or "icloud"
    readonly property bool cloudShown: tab === "cloud"
    signal closed()
    signal boxAsked()
    signal detailsAsked()
    signal removalAsked(real limit)
    signal leavingAsked()
    signal signInAsked()
    signal signOutAsked()
    visible: false
    cardWidth: 540
    spacing: 20
    function open() { cloud.refresh(); icloud.refresh(); apple.show(); if (!cloud.on) place.look(); settings.show(); reading.show(); visible = true; forceActiveFocus() }
    function to(name) { tab = name; forceActiveFocus() }
    // A look at what would come is of no use without its answer in sight
    function close() { visible = false; icloud.forget(); settings.show(); reading.show(); closed() }
    function saved() { settings.saved() }
    onOutsideTapped: close()
    Keys.onPressed: e => {
        const cmd = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier), on = cloud.on, s = settings.s
        if (e.key === Qt.Key_Escape || cmd && e.key === Qt.Key_Comma) close()
        else if (cmd || e.isAutoRepeat) return
        else if (e.key === Qt.Key_Left || e.key === Qt.Key_Right) to(e.key === Qt.Key_Left ? "cloud" : "icloud")
        else if (!cloudShown) { if (!apple.key(e)) return }
        else if (!on && e.text === "b" && place.ready) boxAsked()
        else if (on && e.text === "d") detailsAsked()
        else if (cloud.reads) { if (!reading.key(e)) return }
        else if (s && settings.edited && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter)) settings.saveLimit()
        else if (s && e.text === "s") settings.toggleAuto()
        else if (s && e.text === "r") settings.toggleRemoval()
        else if (s && e.text === "l") { settings.field.input.forceActiveFocus(); settings.field.input.selectAll() }
        else if (s && e.text === "c" && settings.notYet && s.uploaded && !cloud.now) cloud.start("verify")
        else return
        e.accepted = true
    }

    Column {
        width: parent.width
        spacing: 12
        Text { textFormat: Text.PlainText; text: "Settings"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
        Row {
            spacing: 10
            AppSegments {
                c: root.c
                options: [{ label: "Photos Cloud" }, { label: "From iCloud" }]
                current: root.cloudShown ? 0 : 1
                onPicked: i => root.to(i ? "icloud" : "cloud")
            }
            KeyCap { anchors.verticalCenter: parent.verticalCenter; c: root.c; keys: "← →" }
        }
    }
    CloudPlace { id: place; visible: root.cloudShown && !root.cloud.on; width: parent.width; z: 1; c: root.c; cloud: root.cloud; onBoxAsked: root.boxAsked(); onEscaped: root.forceActiveFocus()
        // Set up in it: the keys were in one of its fields
        onVisibleChanged: if (!visible && root.visible) Qt.callLater(() => { if (root.visible) root.forceActiveFocus() })
    }
    CloudSettings {
        id: settings
        visible: root.cloudShown && root.cloud.on && !root.cloud.reads
        width: parent.width
        c: root.c
        cloud: root.cloud
        onDetailsAsked: root.detailsAsked()
        onRemovalAsked: limit => root.removalAsked(limit)
        onDone: root.forceActiveFocus()
    }
    CloudReading {
        id: reading
        visible: root.cloudShown && root.cloud.reads
        width: parent.width
        c: root.c
        cloud: root.cloud
        onDetailsAsked: root.detailsAsked()
        onLeavingAsked: root.leavingAsked()
        onDone: root.forceActiveFocus()
    }
    ICloudSettings {
        id: apple
        visible: !root.cloudShown
        width: parent.width
        c: root.c
        icloud: root.icloud
        writer: root.cloud.writer
        onSignInAsked: root.signInAsked()
        onSignOutAsked: root.signOutAsked()
        onDone: root.forceActiveFocus()
    }
    AppButton { c: root.c; large: true; panelAnswer: true; glyph: "x"; label: "Close"; cap: "Esc"; onClicked: root.close() }
}
