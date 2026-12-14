import QtQuick
import "Blocks.js" as Blocks

// What a sensor says, with its last 24 hours as a small curve when the block has `graph`, or its last seven days as bars
// when it has `days` (#5130): then its value is today's count, and the pointer on a bar or the keys (step) say another
// day's
ThingBlock {
    id: root
    readonly property var curve: block.graph && store.things.curves[entity] || null
    // undefined: not read yet; null: Home Assistant has none of it, and the reading stands alone
    readonly property var stats: block.days ? store.things.daily.sensors[entity] : null
    readonly property var days: stats && usable ? Blocks.days(thing, stats) : null
    readonly property var today: days ? days[days.length - 1] : null
    readonly property string shortDay: days && bars.picked >= 0 ? Blocks.weekday(store.things.daily.dates[bars.picked]) : ""
    value: !usable || stats === undefined ? "" : !days ? Blocks.reading(thing)
         : (today === null ? "–" : Blocks.withUnit(today, thing.unit)) + (card ? " today" : "")
    says: !days ? "" : bars.picked < 0 ? (card ? "" : "Today")
        : days[bars.picked] === null ? "No data on " + shortDay
        : Blocks.withUnit(days[bars.picked], thing.unit) + (bars.picked === days.length - 1 ? " today" : " on " + shortDay)
    lit: usable                          // a reading is what the block is for: never faint
    warm: false
    pressable: false
    function activate() {}
    // Along the days, from today; toEnd: the first, and back to today
    function step(d, toEnd) {
        if (!days) return
        const last = days.length - 1, now = bars.chosen < 0 ? last : bars.chosen
        const to = toEnd ? (d < 0 ? 0 : last) : Math.max(0, Math.min(last, now + d))
        bars.chosen = to === last ? -1 : to
    }
    onSelectedChanged: if (!selected) bars.chosen = -1

    Curve {
        visible: root.curve !== null
        c: root.c
        points: root.curve || []
        width: root.card ? root.controlsWidth : Math.max(60, Math.min(180, root.width * 0.28))
        height: 28
    }
    Bars {
        id: bars
        visible: root.days !== null
        c: root.c
        values: root.days || []
        width: root.card ? root.controlsWidth : Math.max(60, Math.min(180, root.width * 0.28))
        height: 32
    }
}
