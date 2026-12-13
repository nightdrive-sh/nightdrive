import QtQuick
import qs.kit
import "Blocks.js" as Blocks

// The question before something is opened or unlocked (#5068, lib/guard.py): Home Assistant's own name of it, not the
// page's, and what it would open. One at a time; a ⏎ pressed twice in a hurry isn't an answer to a question that has
// only just come.
AppConfirm {
    id: root
    required property QtObject things
    property var asks: []                // [{ ask, job }], the first one shows
    readonly property var ask: asks.length ? asks[0].ask : null
    readonly property int tooSoon: 500   // ms after it came
    property double since: 0
    signal done()
    property bool held: false            // something else asks now: the question waits until it is closed
    visible: ask !== null && !held
    question: ask ? (Blocks.VERBS[ask.action] || "Run") + " " + ask.name + "?" : ""
    detail: ask ? ask.why : ""
    action: ask ? Blocks.VERBS[ask.action] || "Run" : ""
    glyph: ask ? Blocks.VERB_GLYPHS[ask.action] || "play" : "play"
    other: ask && ask.trustable ? "Run, and don't ask again" : ""
    onAskChanged: since = Date.now()
    // What it waited for gives the keys back to the page as it closes, after this has taken them
    onHeldChanged: { since = Date.now(); Qt.callLater(() => { if (root.visible) root.forceActiveFocus() }) }

    function add(ask, job) { asks = asks.filter(a => a.job.id !== job.id).concat([{ ask: ask, job: job }]) }
    function answer(ok, trust) {
        if (ok && Date.now() - since < tooSoon) return
        const job = asks[0].job
        asks = asks.slice(1)
        if (ok) things.yes(job, trust)
        if (!asks.length) done()
    }
    onAnswered: ok => answer(ok, false)
    onOtherChosen: answer(true, true)
}
