import QtQuick

// The ring of a task with tasks inside it (#4279): one segment per task inside, with a gap between them so the count
// shows, filled green as they are done, a progress donut. Past MAX_GAPS segments the gaps would leave no segment to
// see, so it is a continuous arc of the done share over the faint ring. Drawn from the top, clockwise.
Canvas {
    id: ring
    property int total: 0
    property int done: 0
    property color doneColor: "green"
    property color restColor: "grey"
    readonly property int maxGaps: 12          // the PM's default: past ~12 tasks inside, no gaps
    readonly property real stroke: 2.5         // thicker than the plain ring's 1.5, so the green reads as a fill
    readonly property real gapPx: 1.6          // the gap along the ring, in pixels

    onTotalChanged: requestPaint()
    onDoneChanged: requestPaint()
    onDoneColorChanged: requestPaint()
    onRestColorChanged: requestPaint()

    onPaint: {
        const g = getContext("2d")
        g.reset()
        if (total <= 0) return
        const r = (Math.min(width, height) - stroke) / 2
        const cx = width / 2, cy = height / 2
        const top = -Math.PI / 2
        g.lineWidth = stroke
        g.lineCap = "butt"
        function arc(from, to, col) {
            g.beginPath()
            g.strokeStyle = col
            g.arc(cx, cy, r, from, to, false)
            g.stroke()
        }
        if (total > maxGaps) {
            const end = top + 2 * Math.PI * Math.min(done, total) / total
            if (done < total) arc(end, top + 2 * Math.PI, restColor)
            if (done > 0) arc(top, end, doneColor)
            return
        }
        const step = 2 * Math.PI / total
        const gap = total > 1 ? gapPx / r : 0
        for (let i = 0; i < total; i++) {
            const from = top + i * step + gap / 2
            arc(from, from + step - gap, i < done ? doneColor : restColor)
        }
    }
}
