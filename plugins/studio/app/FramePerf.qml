import QtQuick

// The window's frames while measured (#5317): `qs ipc call studio perfStart`, then perfStop's JSON. Off until started,
// so a window not measured pays nothing. Each frame the window shows is counted as it is swapped onto the screen, with
// the time since the one before: Qt draws only when something changed, so while playing that is the playhead's pace
// (the engine's `pos`, ~30 a second), and a long gap is a stutter. Nothing here makes it draw more: a FrameAnimation
// would draw every frame of the screen. What a frame costs to draw is Qt's own log's (QSG_RENDER_TIMING=1). With the
// engine's messages counted (Engine.qml) over the same span.
Item {
    id: perf
    property var engine
    property var times: []
    property real since: 0
    property real last: 0
    property bool on: false
    property int sent0: 0
    property int sentBytes0: 0
    property int heard0: 0
    property int heardBytes0: 0

    function start() {
        times = []
        since = Date.now()
        sent0 = engine.sent; sentBytes0 = engine.sentBytes
        heard0 = engine.heard; heardBytes0 = engine.heardBytes
        last = 0
        on = true
    }

    function stop() {
        on = false
        const secs = Math.max(0.001, (Date.now() - since) / 1000)
        const ms = times.slice().sort((a, b) => a - b)
        const n = ms.length
        const sum = ms.reduce((a, b) => a + b, 0)
        const at = q => n ? ms[Math.min(n - 1, Math.floor(n * q))] : 0
        return {
            secs: secs, frames: n, fps: n / secs,
            avgMs: n ? sum / n : 0, p50Ms: at(0.5), p99Ms: at(0.99), worstMs: n ? ms[n - 1] : 0,
            // Gaps the playhead would be seen to stop in: over 50 and 100 ms
            over50: ms.filter(t => t > 50).length, over100: ms.filter(t => t > 100).length,
            toEngine: (engine.sent - sent0) / secs, toEngineBytes: (engine.sentBytes - sentBytes0) / secs,
            fromEngine: (engine.heard - heard0) / secs, fromEngineBytes: (engine.heardBytes - heardBytes0) / secs
        }
    }

    // A knob turned n steps on the picked track, as a drag does (Volume through Song.setTrack, one gesture): the
    // window's time an edit and the bytes it sends the engine, as JSON (#5317)
    function edits(song, n) {
        const i = song.picked
        const before = song.project.tracks[i].volume
        const sent = engine.sentBytes
        song.beginGesture()
        const t0 = Date.now()
        for (let k = 0; k < n; k++) song.setTrack(i, { volume: 0.3 + 0.4 * (k % 2) })
        const ms = Date.now() - t0
        song.setTrack(i, { volume: before })
        song.endGesture()
        return { edits: n, msPerEdit: ms / n, bytesPerEdit: (engine.sentBytes - sent) / (n + 1) }
    }

    Connections {
        target: perf.on ? perf.Window.window : null
        function onFrameSwapped() {
            const now = Date.now()
            if (perf.last > 0) perf.times.push(now - perf.last)
            perf.last = now
        }
    }
}
