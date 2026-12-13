import QtQuick

// A small line of a day's values, [value or null, …] (lib/history.py): no axes, its lowest and highest at its edges, a
// gap where nothing was known, a dot at its end. A value that never changed is a level line in the middle.
Canvas {
    id: root
    required property QtObject c
    property var points: []
    property color stroke: c.accent
    onPointsChanged: requestPaint()
    onStrokeChanged: requestPaint()
    onWidthChanged: requestPaint()
    onPaint: {
        const g = getContext("2d")
        g.reset()
        const known = points.filter(p => p !== null)
        if (!known.length) return
        const low = Math.min.apply(null, known), high = Math.max.apply(null, known), room = 3
        const x = i => room + i / Math.max(1, points.length - 1) * (width - 2 * room)
        const y = v => high === low ? height / 2 : height - room - (v - low) / (high - low) * (height - 2 * room)
        g.strokeStyle = stroke
        g.lineWidth = 1.5
        g.lineJoin = "round"
        g.beginPath()
        let pen = false
        points.forEach((p, i) => {
            if (p === null) { pen = false; return }
            if (pen) g.lineTo(x(i), y(p)); else g.moveTo(x(i), y(p))
            pen = true
        })
        g.stroke()
        if (points[points.length - 1] !== null) {
            g.fillStyle = stroke
            g.beginPath()
            g.arc(x(points.length - 1), y(points[points.length - 1]), 2.2, 0, 2 * Math.PI)
            g.fill()
        }
    }
}
