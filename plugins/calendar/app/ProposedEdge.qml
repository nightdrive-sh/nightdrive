import QtQuick
import qs

// A proposal's mark on an event in the views (#5132, Proposals.js): a dashed edge around a block, bar or chip that
// Claude proposes to add, or where it would move one to; a red one around one it would remove. An event's old place,
// moving away, has no edge: the view draws it faint and struck through. Under the event's own words, over its fill.
Canvas {
    id: edge
    required property QtObject c
    property string role: ""            // add, to, from, remove (e.proposal.role), "" for none
    property color tint: c.primary
    property real corner: 5
    visible: role === "add" || role === "to" || role === "remove"
    readonly property color stroke: role === "remove" ? c.danger : tint
    onStrokeChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onVisibleChanged: if (visible) requestPaint()
    onPaint: {
        const g = getContext("2d")
        g.reset()
        g.strokeStyle = stroke
        g.lineWidth = 1.5
        g.setLineDash([4, 3])
        const r = Math.min(corner, height / 2), w = width - 1.5, h = height - 1.5
        g.beginPath()
        g.roundedRect(0.75, 0.75, w, h, r, r)
        g.stroke()
    }

}
