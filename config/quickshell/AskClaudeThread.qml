import QtQuick
import qs.kit as Kit
import "kit/ClaudePasted.js" as Pasted

// Ask Claude's conversation as it goes (AskClaudeSession), laid out as the demo docs/demos/ask-claude/index.html (#5487):
// each turn your request dim, in line with the answer's text, with Claude's robot under it at the left (looking about
// while it works), and beside the robot the steps Claude takes (AskClaudeStep: a turning ring, then ✓) and its answer
// as formatted Markdown (AskClaudeAnswer). Turns are kept apart by a faint line. Under a turn's answer, the result
// cards Claude added while it ran (AskClaudeResults.qml, #2245), and a short request's card (AskClaudeConfirm).
// The demo's Pop, for a turn sent from here (expecting): the request rises in and the robot pops up spinning
// (AskClaudeTurnTop), the steps slide in from the left, and the answer comes word by word (AskClaudeRevealer). A
// conversation opened from the history shows as it is. Under the last answer, hint says how to go on while the field
// is folded away ("Type to go on · Esc closes").
// It knows nothing of where it is shown (Ask Claude's card, AskClaudePanel.qml): give it a width, maxHeight and the font.
// The requests and answers can be selected with the mouse (#1904), one message at a time; copySelection() copies it.
// The keyboard stays with the field: the text takes no focus, and the view's owner asks for the copy (⌘C there).
Item {
    id: t
    property int maxHeight: 400
    property int fontSize: 16                      // the base: answers 1 px smaller, requests 2, steps 3 (the demo's 15, 14, 13)
    property int fontWeight: Theme.weight.normal   // the launcher's (#3977: Light read thin in Inter)
    property bool hint: false                      // the last answer ends with how to go on (the field is folded away)
    signal tapped()                                // a click (not a selection) anywhere on it

    // --- Tunables ---
    readonly property int stepHeight: 30           // a scroll step
    readonly property int indent: 34               // the answer's column: the robot (22) and its gap (12)
    readonly property int hintAbove: 12
    readonly property int hintFadeMs: 400
    readonly property int narrowCards: 440  // a thread narrower than this (a phone's screen) gives its cards the whole width
    readonly property int cardX: width < narrowCards ? 0 : indent
    readonly property int cardW: width < narrowCards ? width : width - indent

    property var session: AskClaudeSession   // the toast's, or a window's own (#4502)
    // The message whose text is selected: selecting in another clears it, so there is one selection to copy
    property var selection: null
    readonly property string selectedText: selection ? selection.selectedText : ""
    function copySelection() {
        if (selectedText === "") return false
        // Rich text's selection ends its paragraphs and lines with Unicode's separators, not newlines
        clip.copy(selectedText.replace(/[\u2028\u2029]/g, "\n"))
        return true
    }
    ClipCopy { id: clip }
    // The result cards' one player: a sound started on one card stops another's (AskClaudeCardSound)
    Kit.AppAudio { id: player; app: "Ask Claude" }
    Kit.AppLook { id: look }
    // A right click on a link in an answer: Open Link, Copy URL, Copy Link Text (#5398), as Tasks' thread has
    Kit.AppLinkMenu { id: linkMenu; c: look; openLink: link => t.openLink(link) }
    function openLink(link) { if (/^https?:\/\//i.test(link)) Qt.openUrlExternally(link) }
    function linkMenuAt(item, pos) { linkMenu.at(item, pos) }
    implicitHeight: Math.min(col.implicitHeight, maxHeight)
    clip: true
    // The card's colour: the text fades into it at the bottom while there's more below (#3704)
    property color fadeColor: "transparent"
    readonly property int fadeH: 36

    // --- The Pop (#5487) ---
    // A turn sent from here: from its start (session.starting) until it is done. Its parts animate as they come;
    // a turn read back (the history, a restart) doesn't
    property bool expecting: false
    property int youBefore: 0            // requests in entries when it was sent: one more, and it is there
    property int playedTo: -1            // entries already in view: their delegates come anew as entries change
    property string asked: ""
    property var askedFiles: []
    readonly property int youCount: session.entries.filter(e => e.kind === "you").length
    // The request on its way, shown until its entry comes, by the same AskClaudeTurnTop (lastTop) so its motion goes on
    readonly property bool provisional: expecting && asked !== "" && youCount <= youBefore
    // Nothing to show yet (a request on its way, before it rises in): the card waits at no height
    readonly property bool empty: session.entries.length === 0 && !provisional && session.live === "" && !session.pendingCard
    readonly property int riseDelay: 130   // the demo's: the words fade up out of the field first (AskClaudeFieldBox.ghost)
    Timer {
        id: riseLater
        interval: t.riseDelay
        onTriggered: {
            if (!t.session.busy) return          // it didn't start, or a new chat came meanwhile
            t.expecting = true
            t.born = ({})
            t.playedTo = t.session.entries.length - 1
            lastTop.rise()
        }
    }
    Connections {
        target: t.session
        // After the words have faded up out of the field (AskClaudeFieldBox.ghost), as the demo's turn waits for them
        function onStartingChanged() {
            if (!t.session.starting || t.expecting || riseLater.running) return
            t.youBefore = t.youCount
            t.asked = t.session.pending
            t.askedFiles = (t.session.pendingFiles || []).map(f => ({ path: f.path, name: f.name || f.path.replace(/^.*\//, ""), image: Pasted.isPicture(f) }))
            riseLater.restart()
        }
        // Done, or never started (busy goes before starting does, review): a later request is a turn of its own
        function onBusyChanged() { if (!t.session.busy) { t.expecting = false; riseLater.stop() } }
        function onEntriesChanged() {
            if (t.session.entries.length <= t.revealAt) { t.revealAt = -1; revealer.finish() }
            if (t.session.entries.length - 1 < t.playedTo) t.playedTo = t.session.entries.length - 1
        }
        // A new block of the answer: its words come one by one, the live text and then the entry it becomes
        function onLiveChanged() {
            if (t.session.live === "" || !t.expecting || t.revealAt === t.session.entries.length) return
            t.revealAt = t.session.entries.length
            revealer.begin()
        }
    }
    // When an entry came in view while you watched (ms), 0 for one that was there: its delegate plays its coming in
    // from there. They are all made anew as entries change, often within a step's slide (its input, its result), so
    // a new one goes on where the last left off (review)
    property var born: ({})
    function bornAt(index) {
        if (expecting && index > playedTo) {
            playedTo = index
            born[index] = Date.now()
        }
        return born[index] || 0
    }
    property int revealAt: -1             // the entry the revealed answer is (or will be, once its block ends)
    readonly property alias revealer: revealer
    AskClaudeRevealer {
        id: revealer
        readonly property var entry: t.revealAt >= 0 && t.revealAt < t.session.entries.length ? t.session.entries[t.revealAt] : null
        source: t.session.live !== "" ? t.session.live.trim() : entry && entry.kind === "text" ? entry.text || "" : ""
        streaming: t.session.live !== ""
        size: t.fontSize - 1
    }
    // The last request's index: its delegate keeps the room, lastTop draws it
    readonly property int lastYou: {
        const es = session.entries
        for (let i = es.length - 1; i >= 0; i--) if (es[i].kind === "you") return i
        return -1
    }
    property real lastYouY: 0
    // Nothing of Claude's yet after entry i: its robot is in the turn's own row
    function aloneAt(i) { return i === session.entries.length - 1 && session.live === "" }

    // PgUp / PgDn (dir -1 / 1): most of a view's height, so a line stays in sight across the jump
    function page(dir) {
        view.contentY = Math.max(0, Math.min(view.contentHeight - view.height, view.contentY + dir * (view.height - 2 * stepHeight)))
    }
    TapHandler { onTapped: t.tapped() }

    Flickable {
        id: view
        anchors.fill: parent
        contentWidth: width
        contentHeight: col.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        // A mouse drag selects text rather than scrolling (#1904); the touchpad (TouchScroll) and the wheel (below) scroll
        interactive: false
        // The newest stays in view as the conversation grows, unless you scrolled to read: then it stays where you are
        // until you scroll back. The view follows the end until Claude's answer begins, and then stops at the answer's
        // first line, so a long answer reads from its start instead of its end (#3704)
        property bool pinned: true
        function answerTop() {
            if (liveAnswer.visible) return liveAnswer.y
            const es = t.session.entries
            for (let i = es.length - 1; i >= 0 && es[i].kind !== "you"; i--)
                if (es[i].kind === "text") {
                    const it = entries.itemAt(i)
                    return it ? it.y : -1
                }
            return -1
        }
        function target() {
            const end = Math.max(0, contentHeight - height), a = answerTop()
            return a >= 0 ? Math.min(end, Math.max(0, a - 4)) : end
        }
        // Its own moves don't let go, nor the Flickable's: as the content grows it rounds contentY to a whole pixel
        // before the new height reaches us, against the grown target, which left the view unpinned and the ↓ shown
        // when a request and its answer came at once (#4953). Only you scrolling away from where it put the view does.
        property bool placing: false
        property real placedY: 0
        function toEnd() { placing = true; contentY = placedY = target(); placing = false }
        // The ↓ button's way back (#4953): a glide rather than a jump, from at most two screens above so a long way
        // back doesn't take long; pinned again once there, and the end taken again in case the thread grew meanwhile
        function glideToEnd() {
            const to = target(), from = contentY
            if (Math.abs(to - from) < 2) { toEnd(); return }
            contentY = Math.abs(to - from) > height * 2 ? to + (from < to ? -1 : 1) * height * 2 : from
            glide.to = to
            pinned = true   // the button fades at once, as the kit's does
            glide.restart()
        }
        NumberAnimation {
            id: glide
            target: view; property: "contentY"; duration: 260; easing.type: Easing.OutCubic
            onFinished: { view.toEnd(); view.pinned = true }
        }
        onContentYChanged: if (!glide.running && !placing && !(pinned && Math.abs(contentY - placedY) < 1)) pinned = Math.abs(contentY - target()) <= 4
        onContentHeightChanged: if (pinned && !glide.running) toEnd()
        onHeightChanged: if (pinned) toEnd()
        TouchScroll { view: view; step: t.stepHeight }
        // Flickable's own wheel scrolling needs interactive: three steps a notch
        WheelHandler {
            target: null
            acceptedDevices: PointerDevice.Mouse
            onWheel: e => view.contentY = Math.max(0, Math.min(view.contentHeight - view.height,
                                                            view.contentY - e.angleDelta.y / 120 * 3 * t.stepHeight))
        }

        Column {
            id: col
            width: t.width
            bottomPadding: 4
            Repeater {
                id: entries
                model: t.session.entries
                Item {
                    id: entry
                    required property var modelData
                    required property int index
                    readonly property string kind: modelData.kind
                    readonly property var prev: index > 0 ? t.session.entries[index - 1] : null
                    readonly property bool afterStep: prev !== null && prev.kind === "step"
                    // Once, as it is made: when it came, for its coming in
                    property real bornAt: 0
                    Component.onCompleted: bornAt = kind !== "you" ? t.bornAt(index) : 0
                    width: t.width
                    height: kind === "you" ? top.implicitHeight : kind === "step" ? step.implicitHeight
                          : kind === "results" ? (results.visible ? results.height + 10 : 0)
                          : said.implicitHeight + (afterStep ? 4 : 0) + 6
                    Binding { when: entry.index === t.lastYou; target: t; property: "lastYouY"; value: entry.y; restoreMode: Binding.RestoreNone }
                    AskClaudeTurnTop {
                        id: top
                        visible: entry.kind === "you"
                        // The last one is lastTop's, over this one's room; not while lastTop shows the next on its way
                        opacity: entry.index === t.lastYou && !t.provisional ? 0 : 1
                        thread: t
                        width: t.width
                        text: visible ? entry.modelData.text || "" : ""
                        files: visible && entry.modelData.files ? entry.modelData.files : []
                        heard: visible && !!entry.modelData.heard
                        first: entry.index === 0
                        alone: t.aloneAt(entry.index)
                        fontSize: t.fontSize - 2
                    }
                    AskClaudeStep {
                        id: step
                        visible: entry.kind === "step"
                        x: t.indent
                        width: t.width - x
                        text: visible ? entry.modelData.text || "" : ""
                        phase: visible ? entry.modelData.state || "done" : "done"
                        fontSize: t.fontSize - 3
                        bornAt: visible ? entry.bornAt : 0
                    }
                    AskClaudeResults {
                        id: results
                        x: t.cardX
                        y: 4
                        width: t.cardW
                        active: entry.kind === "results"
                        from: active ? entry.modelData.from : 0
                        to: active ? entry.modelData.to : 0
                        player: player
                        fontSize: t.fontSize
                        session: t.session
                    }
                    AskClaudeAnswer {
                        id: said
                        visible: entry.kind === "text" || entry.kind === "error"
                        thread: t
                        x: t.indent
                        y: entry.afterStep ? 4 : 0
                        width: t.width - x
                        text: visible ? entry.modelData.text || "" : ""   // || "": a window's, as it closes (#4502)
                        markdown: entry.kind === "text"
                        revealing: entry.index === t.revealAt && revealer.active
                        revealed: revealer.html
                        color: entry.kind === "error" ? Theme.warning : Theme.text
                        fontSize: t.fontSize - 1
                    }
                }
            }
            // The request on its way: lastTop's room until its entry comes
            Item {
                id: provisionalRoom
                visible: t.provisional
                width: t.width
                height: visible ? lastTop.implicitHeight : 0
            }
            Item {
                visible: liveAnswer.visible
                width: t.width
                height: liveAnswer.implicitHeight + liveAnswer.y + 6
                AskClaudeAnswer {
                    id: liveAnswer
                    readonly property var last: t.session.entries.length ? t.session.entries[t.session.entries.length - 1] : null
                    visible: t.session.live !== ""
                    thread: t
                    x: t.indent
                    y: last && last.kind === "step" ? 4 : 0
                    width: t.width - x
                    text: t.session.live.trim()
                    live: true
                    revealing: t.revealAt === t.session.entries.length && revealer.active
                    revealed: revealer.html
                    fontSize: t.fontSize - 1
                }
            }
            // The running turn's cards as Claude adds them; at its end they move under its answer (a "results" entry)
            Item {
                visible: liveResults.visible
                width: t.width
                height: liveResults.height + 10
                AskClaudeResults {
                    id: liveResults
                    x: t.cardX
                    y: 4
                    width: t.cardW
                    active: t.session.busy
                    from: t.session.turnAt
                    player: player
                    fontSize: t.fontSize
                    session: t.session
                }
            }
            // Claude's card for a short request (Enter and Esc in the field answer it), in the answer's column
            Item {
                visible: t.session.pendingCard
                width: t.width
                height: confirmCard.height + 16
                AskClaudeConfirm {
                    id: confirmCard
                    x: t.cardX
                    y: 8
                    width: t.cardW
                    card: t.session.card
                    fontSize: t.fontSize
                }
            }
            // How to go on, under the last answer while the field is away: the demo's .hint
            Item {
                id: hintRow
                visible: t.hint && t.session.entries.length > 0 && !t.session.busy && !t.session.pendingCard && !revealer.active
                width: t.width
                height: visible ? t.hintAbove + hintText.height + 6 : 0
                opacity: 0
                states: State { when: hintRow.visible; PropertyChanges { hintRow.opacity: 1 } }
                transitions: Transition { NumberAnimation { property: "opacity"; duration: t.hintFadeMs } }
                Row {
                    id: hintText
                    x: t.indent
                    y: t.hintAbove
                    spacing: 4
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        textFormat: Text.PlainText
                        text: "Type to go on  ·"
                        color: Theme.dim
                        font { family: Theme.font; pixelSize: t.fontSize - 4 }
                    }
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: esc.implicitWidth + 10; height: esc.implicitHeight + 2
                        radius: 4
                        color: Theme.card
                        Text {
                            id: esc
                            anchors.centerIn: parent
                            textFormat: Text.PlainText
                            text: "Esc"
                            color: Theme.text
                            font { family: Theme.font; pixelSize: t.fontSize - 4 }
                        }
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        textFormat: Text.PlainText
                        text: "closes"
                        color: Theme.dim
                        font { family: Theme.font; pixelSize: t.fontSize - 4 }
                    }
                }
            }
        }
        // The last turn's start, over its room (the entry's, or provisionalRoom's before the entry comes): one item, so
        // its Pop goes on when the request's entry takes over from the provisional
        AskClaudeTurnTop {
            id: lastTop
            readonly property var entry: t.lastYou >= 0 ? t.session.entries[t.lastYou] : null
            visible: t.provisional || entry !== null
            thread: t
            y: t.provisional ? provisionalRoom.y : t.lastYouY
            width: t.width
            text: t.provisional ? t.asked : entry ? entry.text || "" : ""
            files: t.provisional ? t.askedFiles : entry && entry.files ? entry.files : []
            heard: !t.provisional && entry !== null && !!entry.heard
            first: t.provisional ? t.session.entries.length === 0 : t.lastYou === 0
            alone: t.provisional || t.aloneAt(t.lastYou)
            running: t.session.busy
            fontSize: t.fontSize - 2
        }
    }
    // More below: the last lines fade out, so a cut-off answer reads as one that goes on
    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: t.fadeH
        visible: view.contentY < view.contentHeight - view.height - 1
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.rgba(t.fadeColor.r, t.fadeColor.g, t.fadeColor.b, 0) }
            GradientStop { position: 1; color: t.fadeColor }
        }
    }
    // The round ↓ of the kit's threads (ClaudeToEnd, #4948), with this thread's own follow state: shown while you read
    // back (not pinned), a click glides back to where the view follows, the answer's first line or the end (#4953)
    QtObject {
        id: followView
        readonly property bool pinned: view.pinned
        readonly property int count: t.session.entries.length
        readonly property real contentHeight: view.contentHeight
        readonly property real height: view.height
    }
    Kit.ClaudeToEnd {
        c: look
        // ClaudeFollow's shape: on, and a view with count, contentHeight and height (a Flickable has no count). The
        // names are kept apart from the Flickable's id, which the follow's own `view` would hide
        follow: QtObject {
            readonly property bool on: followView.pinned
            readonly property QtObject view: followView
        }
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 10
        onClicked: view.glideToEnd()
    }
}
