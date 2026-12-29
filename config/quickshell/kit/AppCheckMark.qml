import QtQuick
import qs

// The check in the middle of its box or disc, as it is drawn: AppCheck, a swatch, a picture in use, a photo marked, a story read.
// A plain anchors.centerIn put it up to a pixel up and left (#6264): it centres by whole pixels, the glyph is drawn on
// them too, and Lucide's check is half a unit of 24 above its own box's middle. So neither rounds here, and it goes
// down by that half unit.
// Part of the apps' kit (README.md).
Text {
    property int size: 14
    anchors { centerIn: parent; alignWhenCentered: false; verticalCenterOffset: size / 48 }
    renderType: Text.QtRendering
    textFormat: Text.PlainText
    text: Icons.g("check")
    font { family: Icons.family; pixelSize: size }
}
