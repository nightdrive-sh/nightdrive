import QtQuick
import "AskClaudeReveal.js" as Reveal
import "AskClaudeMarkdown.js" as Md

// The clock of an answer coming in word by word (#5487, the demo's Pop): one word every wordEvery ms, each fading in
// over wordFade ms, as docs/demos/ask-claude/index.html times them. Claude streams faster than that: once more than
// catchUp words wait, more come per step, so the words never fall far behind what has come.
// AskClaudeThread gives it the text being written (source, the live answer and then the entry it becomes) and shows
// html for that answer while active; AskClaudeReveal.js cuts the words and fades them.
QtObject {
    id: r
    property string source: ""
    property bool streaming: false        // more may still come: the half-done tail is made whole (AskClaudeMarkdown)
    property int size: 15                 // the answer's font size, for its Markdown's headings
    property color color: Theme.text

    // --- Tunables: the demo's T.wordEvery and T.wordFade ---
    readonly property int wordEvery: 58
    readonly property int wordFade: 350
    readonly property int catchUp: 24     // words waiting before the steps take more than one
    readonly property int frameMs: 33     // the fades' redraws: the text's HTML is made anew each one

    property int shown: 0                 // words in view
    property var times: []                // when each of the last words came (ms), the newest last
    property real nextAt: 0
    readonly property int total: Reveal.count(source)
    readonly property bool active: shown < total || times.length > 0
    property string html: ""

    // A new answer starts from nothing
    function begin() { shown = 0; times = []; nextAt = 0; html = ""; tick.restart() }
    // Shown whole at once (the answer was left, a history opened)
    function finish() { shown = total; times = []; html = ""; tick.stop() }

    onSourceChanged: if (shown < total || times.length) tick.start()

    function step() {
        const now = Date.now()
        if (nextAt === 0) nextAt = now
        const waiting = total - shown
        const per = waiting > catchUp ? Math.ceil(waiting / catchUp) : 1
        const t = times.slice()
        while (shown < total && now >= nextAt) {
            const n = Math.min(per, total - shown)
            shown += n
            for (let i = 0; i < n; i++) t.push(now)
            nextAt += wordEvery
        }
        if (shown >= total) nextAt = 0
        // Only the words still fading are kept, the newest last
        while (t.length && now - t[0] >= wordFade) t.shift()
        times = t
        const alphas = t.slice().reverse().map(at => Math.min(1, (now - at) / wordFade))
        const md = Md.html(Reveal.cut(source, shown), Theme, size, streaming || shown < total)
        html = Reveal.fade(md, String(color), alphas)
        // All in and still: the answer shows itself, until more comes (onSourceChanged)
        if (!active) tick.stop()
    }
    property Timer tick: Timer {
        interval: r.frameMs
        repeat: true
        triggeredOnStart: true
        onTriggered: r.step()
    }
}
