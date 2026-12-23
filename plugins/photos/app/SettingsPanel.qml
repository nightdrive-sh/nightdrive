import QtQuick
import qs
import qs.kit

// Photos' settings (⌘,, the gear by the sidebar's title, `photos settings`): Photos Cloud, set up here (CloudPlace) or as it is
// (CloudSettings)
AppPanel {
    id: root
    required property var cloud             // Cloud.qml
    signal closed()
    signal boxAsked()
    signal detailsAsked()
    signal removalAsked(real limit)
    visible: false
    cardWidth: 540
    spacing: 20
    function open() { cloud.refresh(); if (!cloud.on) place.look(); settings.show(); visible = true; forceActiveFocus() }
    function close() { visible = false; settings.show(); closed() }
    function saved() { settings.saved() }
    onOutsideTapped: close()
    Keys.onPressed: e => {
        const cmd = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier), on = cloud.on, s = settings.s
        if (e.key === Qt.Key_Escape || cmd && e.key === Qt.Key_Comma) close()
        else if (cmd || e.isAutoRepeat) return
        else if (!on && e.text === "b" && place.ready) boxAsked()
        else if (on && e.text === "d") detailsAsked()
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
        spacing: 4
        Text { textFormat: Text.PlainText; text: "Settings"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
        Text { textFormat: Text.PlainText; text: "Photos Cloud"; color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body }
    }
    CloudPlace { id: place; visible: !root.cloud.on; width: parent.width; z: 1; c: root.c; cloud: root.cloud; onBoxAsked: root.boxAsked(); onEscaped: root.forceActiveFocus() }
    CloudSettings {
        id: settings
        visible: root.cloud.on
        width: parent.width
        c: root.c
        cloud: root.cloud
        onDetailsAsked: root.detailsAsked()
        onRemovalAsked: limit => root.removalAsked(limit)
        onDone: root.forceActiveFocus()
    }
    AppButton { c: root.c; large: true; panelAnswer: true; glyph: "x"; label: "Close"; cap: "Esc"; onClicked: root.close() }
}
