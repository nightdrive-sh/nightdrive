import QtQuick

// A few days as bars, [value or null, …], the last one today's in the theme's colour: no axes, a thin line for a day of
// nothing and a gap for one nothing is known of. `picked` is the day whose number the block says: the pointer's, else
// the keys' (SensorBlock).
Item {
    id: root
    required property QtObject c
    property var values: []
    property int chosen: -1              // the keys' day; -1: none
    readonly property int count: values.length
    readonly property int over: hover.hovered && !c.pointerAway && count ? Math.max(0, Math.min(count - 1, Math.round((hover.point.position.x - bar / 2) / Math.max(1, pace)))) : -1
    readonly property int picked: over >= 0 ? over : chosen
    // The first and the last stand at the edges, as the curve's ends do
    readonly property int most: 44       // px a bar is wide at most: a tile across the page would have slabs
    readonly property int bar: Math.max(2, Math.min(most, Math.round(width / Math.max(1, count) * 0.72)))
    readonly property real pace: (width - bar) / Math.max(1, count - 1)
    readonly property int thin: 2
    // Below nothing only what a net meter counts back
    readonly property real high: Math.max(0, ...values.filter(v => v !== null))
    readonly property real low: Math.min(0, ...values.filter(v => v !== null))
    function tall(v) { return high === low ? thin : Math.max(thin, Math.abs(v) / (high - low) * height) }
    readonly property real ground: high === low ? height : height * high / (high - low)

    HoverHandler { id: hover }
    Repeater {
        model: root.count                // by number, so a bar grows instead of being made anew
        Rectangle {
            required property int index
            readonly property var value: root.values[index] === undefined ? null : root.values[index]
            readonly property bool today: index === root.count - 1
            visible: value !== null
            width: root.bar
            height: value === null ? 0 : root.tall(value)
            x: Math.round(index * root.pace)
            y: value < 0 ? Math.min(root.height - height, root.ground) : Math.max(0, root.ground - height)
            radius: Math.min(2, height / 2)
            color: today ? root.c.accent : root.picked === index ? root.c.text : root.c.faint
            opacity: today || root.picked === index ? 1 : 0.6
            Behavior on height { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
        }
    }
}
