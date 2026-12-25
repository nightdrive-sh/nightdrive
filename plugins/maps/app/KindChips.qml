import QtQuick
import qs.kit

// The kinds of service the empty search offers, each a button with its icon
Flow {
    id: root
    required property QtObject c
    property var kinds: []
    property int index: -1              // the one the arrows are on
    signal picked(var kind)
    spacing: 6
    Repeater {
        model: root.kinds
        delegate: AppButton {
            required property var modelData
            required property int index
            c: root.c; glyph: modelData.glyph; label: modelData.label
            tinted: root.index === index
            onClicked: root.picked(modelData)
        }
    }
}
