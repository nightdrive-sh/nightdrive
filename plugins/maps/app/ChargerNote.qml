import QtQuick
import qs
import qs.kit

// What the map says of the charging points themselves: that they can't be read, that it takes a while, or that all in sight is
// outside the country they are known in. An empty place inside it says nothing: the map without marks tells that.
AppFloatCard {
    id: root
    required property QtObject chargers
    property bool abroad: false
    property real room: 300             // px it may take
    readonly property string words: !chargers.on ? "" : chargers.trouble ? chargers.trouble
        : !chargers.sites ? (chargers.slow ? "Reading the charging points…" : "")
        : abroad ? "Charging points are shown only in " + chargers.country + "." : ""
    width: Math.min(said.implicitWidth + 28, room); height: said.height + 18
    Text {
        id: said
        anchors.centerIn: parent
        width: Math.min(implicitWidth, root.room - 28)
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.words
        color: root.chargers.trouble ? root.c.danger : root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.body
    }
}
