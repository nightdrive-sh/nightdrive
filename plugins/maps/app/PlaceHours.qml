import QtQuick
import qs
import qs.kit

// The card's opening hours: open or closed now and until when, and the week from today, which a click folds. Hours that
// can't be read (lib/hours.py) show as they are written, with no word on now.
Column {
    id: root
    required property QtObject c
    required property var hours         // { raw, now, week, holiday }
    property bool unfolded: true
    readonly property var now: hours.now
    readonly property string words: {
        if (!hours.week) return hours.raw
        if (!now) return "Opening hours"
        if (now.always) return "Open round the clock"
        if (!now.time) return "Closed"
        const at = Regional.time(now.time === "24:00" ? "00:00" : now.time), day = now.days >= 7 ? "next " + hours.week[0].day : now.days > 0 ? hours.week[now.days].day : ""
        if (now.open) return "Open until " + (now.days > 1 ? day + " " : "") + at
        return "Closed · opens " + (now.days === 1 ? "tomorrow " : now.days ? day + " " : "") + at
    }
    function span(s) { return s.map(t => Regional.time(t === "24:00" ? "00:00" : t)).join(" – ") }
    function day(spans) {
        if (!spans.length) return "Closed"
        return spans.map(s => s[0] === "00:00" && s[1] === "24:00" ? "Round the clock" : span(s)).join(", ")
    }
    spacing: 4

    component Cell: Text {
        property bool today: false
        textFormat: Text.PlainText
        color: today ? root.c.text : root.c.dim
        font.family: root.c.font; font.pixelSize: Theme.size.small
        font.weight: today ? Theme.weight.medium : Theme.weight.normal; font.features: { "tnum": 1 }
    }

    Item {
        width: parent.width
        height: Math.max(20, line.height)
        Text {
            id: line
            width: Math.min(implicitWidth, parent.width - (fold.visible ? 22 : 0))
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            text: root.words
            color: !root.now ? root.c.text : root.now.open ? root.c.ok : root.c.warning
            font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: root.now ? Theme.weight.medium : Theme.weight.normal
        }
        Text {
            id: fold
            visible: !!root.hours.week
            anchors.left: line.right; anchors.leftMargin: 6
            y: line.y + 1
            textFormat: Text.PlainText
            text: Icons.g(root.unfolded ? "chevron-up" : "chevron-down"); font.family: Icons.familyLight; font.pixelSize: 15
            color: root.c.dim
        }
        HoverHandler { enabled: fold.visible; cursorShape: Qt.PointingHandCursor }
        TapHandler { enabled: fold.visible; onTapped: root.unfolded = !root.unfolded }
    }
    Repeater {
        model: root.unfolded && root.hours.week ? root.hours.week : []
        delegate: Item {
            required property var modelData
            required property int index
            width: root.width
            height: times.height
            Cell { today: index === 0; text: modelData.day }
            Cell { id: times; today: index === 0; x: 92; width: parent.width - x; wrapMode: Text.Wrap; text: root.day(modelData.spans) }
        }
    }
    Text {
        visible: root.hours.holiday && !!root.now
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: "The holiday may change today's hours."
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
}
