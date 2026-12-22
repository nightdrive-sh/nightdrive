import QtQuick
import qs.kit

// One Claude Code account's tokens a day over the last 7 days in the Claude menu (ClaudeMenu.qml; #5681): a bar a day,
// today at the right, its day under it and the count over today's, the biggest day's and the one under the pointer.
// days is one of topbar/scripts/claude-tokens' accounts': [{ date: "2026-12-22", tokens }]. Hidden without any (the
// account isn't known yet).
Column {
    id: t
    width: parent ? parent.width : 300
    spacing: 10
    visible: loading || failed || days.length > 0

    property var days: []
    property bool loading: false     // the first count reads a week of transcripts: a few seconds
    property bool failed: false
    property int hovered: -1

    readonly property real biggest: days.reduce((most, d) => Math.max(most, d.tokens), 0)
    readonly property int biggestAt: days.findIndex(d => d.tokens > 0 && d.tokens === biggest)

    // "940", "12k", "1.2M", "18M": two or three digits, to fit over a bar
    function brief(n) {
        for (const [size, unit] of [[1e9, "B"], [1e6, "M"], [1e3, "k"]])
            if (n >= size * 0.9995) return (n / size < 9.95 ? (n / size).toFixed(1).replace(/\.0$/, "") : Math.round(n / size)) + unit
        return String(n)
    }

    MenuSection { apart: true; title: "Tokens"; subtitle: "last 7 days" }

    MenuNote { text: t.days.length > 0 ? "" : t.loading ? "Counting…" : t.failed ? "The tokens couldn't be counted" : "" }

    Row {
        id: chart
        width: parent.width
        visible: t.days.length > 0
        readonly property int barRoom: 56
        Repeater {
            model: t.days
            delegate: Item {
                id: day
                required property var modelData
                required property int index
                readonly property bool today: index === t.days.length - 1
                readonly property bool over: t.hovered === index
                width: chart.width / t.days.length
                height: count.height + chart.barRoom + name.height + 8

                HoverHandler {
                    onHoveredChanged: {
                        if (hovered) t.hovered = day.index
                        else if (t.hovered === day.index) t.hovered = -1
                    }
                }
                Text {
                    id: count
                    anchors { horizontalCenter: parent.horizontalCenter; bottom: bar.top; bottomMargin: 3 }
                    // The pointer's day alone while there is one, so its count is the one that is read
                    visible: t.hovered >= 0 ? day.over : day.today || day.index === t.biggestAt
                    text: t.brief(day.modelData.tokens)
                    color: day.over || day.today ? Theme.text : Theme.dim
                    font { family: Theme.font; pixelSize: Theme.px(10) }
                }
                Rectangle {
                    id: bar
                    anchors { horizontalCenter: parent.horizontalCenter; bottom: name.top; bottomMargin: 5 }
                    width: Math.min(26, parent.width - 8)
                    // A day without use is a thin line, one with little still shows as a bar
                    height: day.modelData.tokens > 0 ? Math.max(4, Math.round(chart.barRoom * day.modelData.tokens / t.biggest)) : 2
                    radius: Math.min(3, height / 2)
                    color: day.modelData.tokens > 0 ? Theme.accent : Theme.border
                    opacity: day.modelData.tokens === 0 || day.today || day.over ? 1 : 0.5
                }
                Text {
                    id: name
                    anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom }
                    // Its date read as local (a bare date would be midnight UTC: the day before in America)
                    text: Regional.dayName(new Date(day.modelData.date + "T12:00:00").getDay(), true)
                    color: day.over || day.today ? Theme.text : Theme.dim
                    font { family: Theme.font; pixelSize: Theme.px(10) }
                }
            }
        }
    }
}
