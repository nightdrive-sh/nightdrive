import QtQuick

// A setting that is on or off in a menu: the icon, the label and a switch at the right edge, laid out as MenuSliderRow
// (Display's Night light under its brightness, Battery's Low Power Mode). A click anywhere on it turns it.
// Keyboard navigation (⌘⇧Space) comes with it.
Item {
    id: r
    property string icon: ""
    property color iconColor: Theme.text
    property string label: ""
    property int gap: 12               // between the icon and the label
    property bool checked: false
    property bool navSelected: false
    readonly property bool navEnabled: visible
    function navActivate() { r.toggled() }
    signal toggled()

    width: parent ? parent.width : 300
    height: 30
    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: r.toggled() }
    Text {
        id: glyph
        width: 22
        anchors.verticalCenter: parent.verticalCenter
        horizontalAlignment: Text.AlignHCenter
        text: Icons.g(r.icon)
        color: r.iconColor
        font { family: Icons.family; pixelSize: 18 }
    }
    Text {
        anchors { left: glyph.right; leftMargin: r.gap; verticalCenter: parent.verticalCenter }
        text: r.label
        color: Theme.text
        font { family: Theme.font; pixelSize: Theme.size.body }
    }
    Toggle {
        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
        checked: r.checked
        navSelected: r.navSelected
        onToggled: r.toggled()
    }
}
