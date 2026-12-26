import QtQuick
import qs
import qs.kit

// The open route's buttons for a stop on the way (SuggestStops): Charge, Food, Cafe. Under them why there is none
Column {
    id: root
    required property QtObject c
    required property QtObject ideas
    spacing: 6
    Flow {
        width: parent.width
        spacing: 6
        Repeater {
            model: root.ideas.kinds
            delegate: AppButton {
                required property var modelData
                readonly property bool mine: !!root.ideas.kind && root.ideas.kind.id === modelData.id
                c: root.c
                busy: mine && root.ideas.busy; glyph: busy ? "loader-circle" : modelData.glyph
                label: modelData.label; tinted: mine
                tip: "Suggest a " + modelData.one + " on the way"; keys: modelData.key || ""; tipAlign: "left"
                enabled: root.ideas.ready; opacity: enabled ? 1 : 0.5
                onClicked: root.ideas.press(modelData)
            }
        }
    }
    Text {
        visible: text !== ""
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.ideas.trouble
        color: root.c.warning; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
}
