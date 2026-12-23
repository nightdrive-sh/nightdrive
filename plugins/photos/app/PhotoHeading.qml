import QtQuick
import qs
import qs.kit
import "Words.js" as Words

// A heading of the timeline: a year's or a month's (big), a day's or in the Trash its days left, and how many photos it has. The months' and days'
// names by the region, as everywhere
Item {
    id: root
    required property QtObject c
    required property var spot              // its place in the layout ({ x, y, w, big, key, count }), null for one not in use
    readonly property bool big: !!spot && spot.big
    visible: spot !== null
    x: spot ? spot.x : 0
    y: spot ? spot.y : 0
    width: spot ? spot.w : 0
    height: big ? 34 : 24
    function words(key) {
        if (key.startsWith("left:")) return Words.left(Number(key.slice(5)))
        if (key.length === 4) return key
        if (key.length === 7) return Regional.format(key + "-01", "month")
        return Regional.format(key, Regional.region.order === "mdy" ? "ddd, MMMM d" : "ddd d MMMM")
    }
    Text {
        id: name
        textFormat: Text.PlainText
        anchors.baseline: parent.top; anchors.baselineOffset: root.big ? 25 : 17
        width: Math.min(implicitWidth, parent.width - (count.visible ? count.implicitWidth + count.anchors.leftMargin : 0))
        elide: Text.ElideRight
        text: root.spot ? root.words(root.spot.key) : ""
        font.family: root.c.font
        font.pixelSize: !root.big ? Theme.size.body : root.c.compact ? Theme.size.heading : Theme.size.display
        font.weight: root.big ? Theme.weight.demibold : Theme.weight.medium
        color: root.big ? root.c.title : root.c.text
    }
    Text {
        id: count
        textFormat: Text.PlainText
        anchors.left: name.right; anchors.leftMargin: root.big ? 10 : 7; anchors.baseline: name.baseline
        visible: !!root.spot && (root.big || root.spot.count > 1)
        text: !root.spot ? "" : root.big ? Words.photos(root.spot.count) : root.spot.count
        font.family: root.c.font; font.pixelSize: Theme.size.small
        color: root.c.faint
    }
}
