import QtQuick
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M

// The car's charge doesn't last a route, or not to one of its places: a red battery whose tip says so and how far it does (#6075;
// "No charge" read as "free", and the range on every way was too much). Not a charger's bolt, whose red on the map is one out of order.
Text {
    id: root
    required property QtObject c
    property var out: null              // where it runs out, metres from the start; null: it only leaves less than the user wants
    property bool there: false          // at a place
    textFormat: Text.PlainText
    text: Icons.g("battery-warning"); font.family: Icons.familyLight; font.pixelSize: 16
    color: c.danger
    HoverHandler { id: over }
    Tip {
        x: parent.width - width; y: parent.height + 8
        c: root.c; hovered: over.hovered; wrap: true
        text: (root.there ? "Requires charging to get here" : "Requires charging") + (root.out === null ? "" : "\nThis charge lasts about " + M.distance(Charge.rough(root.out), Prefs.imperial))
    }
}
