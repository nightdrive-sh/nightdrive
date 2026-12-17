import QtQuick
import QtQuick.Effects
import qs

// The card a floating part sits on (AppMenu's rows, Tasks' due popup, #4970): the solid ground with rounded corners and
// a soft shadow under it, no edge. It floats over rows of the same colour with no scrim, so the shadow is what keeps it
// apart, as a menu on a Mac (an edge in the theme colour drew the eye more than the rows did, #3875). Its children are
// laid on it as on a Rectangle; it takes no clicks itself (the part puts a MouseArea in it, so a click between its
// rows stays there). Part of the apps' kit (README.md).
Rectangle {
    id: root
    required property QtObject c
    radius: 10
    color: c.solid
    // Under the card (z below 0 draws under its parent), following it wherever it is placed
    RectangularShadow {
        z: -1
        width: root.width; height: root.height
        radius: root.radius
        blur: 36
        offset.y: 10
        color: Qt.rgba(0, 0, 0, 0.75)
    }
}
