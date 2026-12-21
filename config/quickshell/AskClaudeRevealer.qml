import QtQuick
import "AskClaudeReveal.js" as Reveal
import "AskClaudeMarkdown.js" as Md

// The clock of an answer coming in a line at a time (#5579): each new line (or a few, when more wait) fades in over
// fadeMs while it rises a little into place (AskClaudeAnswer draws it), and the next comes when it is in. It was word by
// word (the demo's Pop, #5487), which read slowly and moved under the eye. A line still being written waits until it
// ends, so a step is a whole line; once more than steps lines wait (Claude wrote faster, or the answer came at once),
// they come in at most steps steps, so even a long answer is all in within a second.
// AskClaudeThread gives it the text being written (source, the live answer and then the entry it becomes); while
// active, the answer shows before (the lines already in) and, over it, html (those and the coming ones) at progress.
QtObject {
    id: r
    property string source: ""
    property bool streaming: false        // more may still come: its last line waits for its end
    property int size: 15                 // the answer's font size, for its Markdown's headings

    // --- Tunables ---
    readonly property int fadeMs: 200     // a step's fade and rise
    readonly property int steps: 4        // a backlog comes in at most this many steps

    property int shown: 0                 // lines in view, the coming ones too
    property int base: 0                  // lines wholly in
    property real progress: 1             // the coming lines' fade: 0 to 1
    readonly property int total: Reveal.count(source, streaming)
    // Still coming: lines to show, one fading, or the line being written (its words aren't shown until it ends)
    readonly property bool active: shown < total || progress < 1 || (streaming && /\S[^\n]*$/.test(source))
    property string before: ""            // the lines wholly in, as HTML
    property string html: ""              // and the coming ones

    // A new answer starts from nothing
    function begin() { fade.stop(); shown = 0; base = 0; progress = 1; before = ""; html = ""; next() }
    // Shown whole at once (the answer was left, a history opened)
    function finish() { fade.stop(); shown = total; base = total; progress = 1; before = ""; html = "" }

    onTotalChanged: if (!fade.running) next()
    onStreamingChanged: if (!fade.running) next()

    function next() {
        if (shown >= total) {
            // The last lines once the text is written whole: what ready() made of them may differ
            if (shown > 0) html = Md.html(Reveal.cut(source, shown), Theme, size, streaming)
            return
        }
        const waiting = total - shown
        base = shown
        shown += waiting > steps ? Math.ceil(waiting / steps) : 1
        before = html
        html = Md.html(Reveal.cut(source, shown), Theme, size, streaming || shown < total)
        progress = 0
        fade.restart()
    }
    property NumberAnimation fade: NumberAnimation {
        target: r; property: "progress"; from: 0; to: 1; duration: r.fadeMs; easing.type: Easing.OutCubic
        onFinished: { r.base = r.shown; r.next() }
    }
}
