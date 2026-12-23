import QtQuick
import qs
import "Actions.js" as Actions

// A pad: lit in its own light, as the service says it is on the device (a run's state, a lamp's colour), blinking where
// that one asks for you; with an action and no light, dim. The action's icon and name on it: a run's own name.
Rectangle {
    id: root
    required property var view
    property var entry: null
    property var live: null
    readonly property color light: live ? Actions.light(live) : view.c.dim
    readonly property bool lit: !!live
    readonly property real shine: !entry ? 0 : !lit ? 0.18 : live.pulse && view.blink ? 0.4 : 1
    // Dark words on a light that is bright to the eye
    readonly property bool onBright: lit && shine === 1 && 0.299 * light.r + 0.587 * light.g + 0.114 * light.b > 0.52
    readonly property color ink: onBright ? "#17131c" : "#ffffff"
    readonly property string words: !entry ? "" : live && live.name ? live.name.replace(/^#\d+\s*/, "").split(":")[0]
                                  : entry.action === "claude.run" ? "No run" : entry.short
    radius: 6 * view.unit
    color: view.padOff
    Rectangle {
        anchors.fill: parent
        radius: parent.radius
        color: root.light
        opacity: root.shine
        Behavior on opacity { NumberAnimation { duration: 200 } }
    }
    Text {
        textFormat: Text.PlainText
        visible: root.entry !== null
        x: root.view.small ? (parent.width - width) / 2 : 6 * root.view.unit
        y: root.view.small ? (parent.height - height) / 2 : 5 * root.view.unit
        text: root.entry ? Icons.g(root.entry.icon) : ""
        font.family: Icons.familyLight
        font.pixelSize: Math.max(1, (root.view.small ? 24 : 16) * root.view.unit)
        color: root.ink
    }
    Text {
        textFormat: Text.PlainText
        visible: root.entry !== null && !root.view.small
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 6 * root.view.unit; bottomMargin: 5 * root.view.unit }
        text: root.words
        wrapMode: Text.WordWrap
        maximumLineCount: 2
        elide: Text.ElideRight
        lineHeight: 0.95
        font.family: root.view.c.font
        font.pixelSize: Math.max(9, Math.min(Theme.size.body, 11 * root.view.unit))
        font.weight: Theme.weight.medium
        color: root.ink
    }
}
