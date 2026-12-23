import QtQuick
import qs
import qs.kit
import "Rows.js" as Rows
import "Words.js" as Words

// Going far back (#5720): a strip at the timeline's right with a bar for each month, as long as the month has photos,
// the newest at the top. The bars swell near the pointer, and a card shows the month and a photo of it before you go
// there; a press or a drag goes. The strip goes by time, each month as high, not by the page: a summer of a thousand
// photos would leave the years around it no room.
Item {
    id: root
    required property QtObject c
    required property var grid
    readonly property var months: grid.strip ? grid.lay.months : []
    visible: months.length > 0
    width: grid.stripWidth

    readonly property int above: 14
    readonly property int below: 18
    readonly property real run: height - above - below
    readonly property real slot: months.length ? run / months.length : 1
    readonly property int full: c.compact ? 18 : 30         // the longest bar
    readonly property int greatest: Math.max(0, months.reduce((m, q) => Math.max(m, q.count), 0))
    readonly property int now: Rows.monthAt(grid.lay, grid.contentY + 40)

    readonly property bool pointed: mouse.containsMouse || mouse.pressed
    property real swell: pointed ? 1 : 0
    Behavior on swell { NumberAnimation { duration: 120 } }
    property real at: 0                                     // the pointer
    readonly property int month: Math.max(0, Math.min(months.length - 1, Math.floor((at - above) / slot)))

    // The page's place for one of the strip: within a month as far down as the pointer is within its slot
    function go() {
        const f = Math.max(0, Math.min(months.length, (at - above) / slot)), i = Math.min(months.length - 1, Math.floor(f))
        const a = months[i].y, b = i + 1 < months.length ? months[i + 1].y : grid.lay.height
        grid.scrollTo(f < 0.4 ? 0 : a - 40 + (b - a) * (f - i))
    }

    Repeater {
        model: root.months.length           // not the months: each step of a resize lays them out anew, and the bars stay
        Rectangle {
            required property int index
            readonly property int count: root.months[index]?.count ?? 0
            readonly property real middle: root.above + (index + 0.5) * root.slot
            readonly property real near: root.swell > 0 ? Math.exp(-Math.pow((middle - root.at) / 26, 2)) * root.swell : 0
            width: 3 + Math.sqrt(count / Math.max(1, root.greatest)) * (root.full - 3) + near * 22
            height: Math.max(1.5, Math.min(root.slot - 1.2, 4 + near * 3))
            x: root.width - 8 - width
            y: middle - height / 2
            radius: height / 2
            color: index === root.now ? root.c.primary : Qt.rgba(root.c.dim.r, root.c.dim.g, root.c.dim.b, 0.38 + near * 0.5)
        }
    }
    // The years where they begin, those that have room under the one before
    readonly property var years: {
        const out = []
        let last = -99
        months.forEach((m, i) => {
            const y = above + (i + 0.5) * slot, year = m.key.slice(0, 4)
            if (i && months[i - 1].key.slice(0, 4) === year || y - last < 17) return
            last = y
            out.push({ year: year, y: y })
        })
        return out
    }
    Repeater {
        model: root.years
        Text {
            required property var modelData
            textFormat: Text.PlainText
            anchors.right: parent.right; anchors.rightMargin: 8 + root.full + 5
            y: Math.max(0, modelData.y - height / 2)
            text: root.c.compact ? "’" + modelData.year.slice(2) : modelData.year
            font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.medium
            color: root.c.dim
            opacity: 1 - root.swell * 0.75
        }
    }
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onPositionChanged: e => { root.at = e.y; if (pressed) root.go() }
        onEntered: root.at = mouseY
        onPressed: e => { root.at = e.y; root.go() }
        onWheel: e => e.accepted = false
    }

    AppFloatCard {
        id: card
        readonly property var of: root.pointed && root.months.length ? root.months[root.month] : null
        property var last: null                             // stays while the card fades
        onOfChanged: if (of) last = of
        c: root.c
        visible: opacity > 0
        opacity: root.pointed ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 100 } }
        color: root.c.raised
        width: 168; height: 88 + 12 + 46
        x: -width - 8
        y: Math.max(4, Math.min(root.height - height - 4, root.at - height / 2))
        Image {
            id: sample
            visible: false
            asynchronous: true
            source: card.last && card.visible ? root.grid.store.thumb(card.last.p, "small", root.grid.store.drawnCount) : ""
        }
        Rectangle {
            x: 6; y: 6; width: parent.width - 12; height: 88; radius: 6
            color: root.c.line
            RoundPicture { anchors.fill: parent; picture: sample; radius: 6; visible: sample.status === Image.Ready }
        }
        Text {
            id: name
            x: 12; y: 101
            textFormat: Text.PlainText
            text: card.last ? Regional.format(card.last.key + "-01", "month") : ""
            font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
            color: root.c.title
        }
        Text {
            anchors.top: name.bottom; x: 12
            textFormat: Text.PlainText
            text: card.last ? Words.photos(card.last.count) : ""
            font.family: root.c.font; font.pixelSize: Theme.size.small
            color: root.c.dim
        }
    }
}
