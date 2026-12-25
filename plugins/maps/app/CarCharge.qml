import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// A route by car's line of the user's electric car, under how it is gone: the charge it starts with, counted by fives, and whether
// the winter's extra is on. Both are kept (Prefs), as the next drive starts much the same.
RowLayout {
    id: root
    required property QtObject c
    readonly property int step: 5
    spacing: 2

    Text {
        Layout.fillWidth: true
        Layout.leftMargin: 12
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: "Charge at start"
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
        HoverHandler { id: over }
        Tip { y: parent.height + 4; c: root.c; text: Prefs.car ? Prefs.car.name + ", " + Prefs.car.usable + " kWh, " + Prefs.car.use + " kWh/100 km" : ""; hovered: over.hovered }
    }
    AppIconButton {
        c: root.c; glyph: "minus"; glyphSize: 14; tip: "Less charge at start"; keys: "<"
        opacity: Prefs.carStart > root.step ? 1 : 0.4
        onClicked: Prefs.setCarStart(Prefs.carStart - root.step)
    }
    Text {
        Layout.preferredWidth: 44
        horizontalAlignment: Text.AlignHCenter
        textFormat: Text.PlainText
        text: Prefs.carStart + " %"
        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold; font.features: { "tnum": 1 }
    }
    AppIconButton {
        c: root.c; glyph: "plus"; glyphSize: 14; tip: "More charge at start"; keys: ">"
        opacity: Prefs.carStart < 100 ? 1 : 0.4
        onClicked: Prefs.setCarStart(Prefs.carStart + root.step)
    }
    AppIconButton {
        Layout.leftMargin: 6
        c: root.c; glyph: "snowflake"; picked: Prefs.winter; tipAlign: "right"
        tip: "In winter +" + Prefs.carWinter + " %: " + (Prefs.winter ? "on" : "off"); keys: "⇧W"
        onClicked: Prefs.setWinter(!Prefs.winter)
    }
}
