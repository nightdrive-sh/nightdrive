import QtQuick
import qs
import qs.kit

// What the map says of the charging points themselves: that they can't be read, that it takes a while, or that all in sight is
// outside the countries they are known in. An empty place inside it says nothing: the map without marks tells that.
AppFloatCard {
    id: root
    required property QtObject chargers
    required property Item map
    property bool listed: false         // a route's are listed: nothing is said of the view
    // Worked out once the map rests, as there are thousands to go through
    property bool abroad: false
    function look() { abroad = chargers.on && !listed && !!chargers.sites && !!map.view && map.width > 0 && chargers.abroad(map.view, map.width, map.height) }
    Timer { id: around; interval: 400; onTriggered: root.look() }
    Connections { target: root.map; function onViewChanged() { around.restart() } }
    Connections { target: root.chargers; function onSitesChanged() { around.restart() } }
    onListedChanged: around.restart()
    property real room: 300             // px it may take
    readonly property string words: !chargers.on ? "" : chargers.trouble ? chargers.trouble
        : !chargers.sites ? (chargers.slow ? "Loading charging points…" : "")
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
