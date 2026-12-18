import QtQuick
import qs

// A count in a small rounded box on the theme's colour (#5425): Studio's Effects tab and its Mixer's "2 fx". Filled
// (strong) beside what is picked or shown, tinted otherwise, as Chat's unread and mention counts are (ChatRow.qml), so
// the two read apart and the text keeps its contrast on either theme. Hidden at 0 or "", taking no width then; centre
// it on the text beside it (anchors.verticalCenter) so it lines up with the label rather than the row's top.
Rectangle {
    id: badge
    required property QtObject c
    property string text: ""
    property bool strong: false
    // Another colour than the theme's for what it says (#5441: Forge's History, a failed print's in c.danger)
    property color tint: c.primary
    property int pixelSize: Theme.size.caption
    readonly property bool shown: text !== "" && text !== "0"
    visible: shown
    implicitWidth: shown ? Math.max(implicitHeight, label.implicitWidth + 12) : 0
    implicitHeight: Math.round(pixelSize * 1.6)
    width: implicitWidth; height: implicitHeight
    radius: 5               // a rounded box, not a pill (#5425)
    color: strong ? tint : Qt.rgba(tint.r, tint.g, tint.b, 0.22)
    Text {
        id: label
        anchors.centerIn: parent
        textFormat: Text.PlainText
        text: badge.text
        font.family: badge.c.font; font.pixelSize: badge.pixelSize
        font.weight: badge.strong ? Theme.weight.bold : Theme.weight.demibold
        font.features: { "tnum": 1 }
        color: badge.strong ? badge.c.solid : Qt.colorEqual(badge.tint, badge.c.primary) ? badge.c.accent : badge.tint
    }
}
