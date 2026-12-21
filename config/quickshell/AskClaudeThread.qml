import QtQuick
import qs.kit as Kit

// Ask Claude's conversation as it goes (AskClaudeSession), laid out as the demo docs/demos/ask-claude/index.html (#5487):
// each turn your request dim, in line with the answer's text, with Claude's robot under it at the left (looking about
// while it works), and beside the robot the steps Claude takes (AskClaudeStep: a turning ring, then ✓) and its answer
// as formatted Markdown (AskClaudeAnswer). While Claude works, the robot is at the conversation's end instead, with a
// line beside it (AskClaudeWorking, #5555), kept in view. Turns are kept apart by a faint line. Under a turn's answer, the result
// cards Claude added while it ran (AskClaudeResults.qml, #2245), and a short request's card (AskClaudeConfirm).
// The demo's Pop, for a turn sent from here (expecting): the request rises in and the robot pops up spinning
// (AskClaudeTurnTop), the steps slide in from the left, and the answer comes a line at a time (AskClaudeRevealer, #5579). A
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

    // --- The Pop (#5487): AskClaudeThreadPop ---
    AskClaudeThreadPop { id: pop; thread: t; onRise: { lastTop.rise(); working.pop() } }
    readonly property alias expecting: pop.expecting
    readonly property alias provisional: pop.provisional
    readonly property alias empty: pop.empty      // nothing to show yet: the card waits at no height
    readonly property alias asked: pop.asked
    readonly property alias askedFiles: pop.askedFiles
    readonly property alias revealAt: pop.revealAt
    readonly property alias revealer: pop.revealer
    function bornAt(index) { return pop.bornAt(index) }
    // The last request's index: its delegate keeps the room, lastTop draws it
    readonly property int lastYou: {
        const es = session.entries
        for (let i = es.length - 1; i >= 0; i--) if (es[i].kind === "you") return i
        return -1
    }
    property real lastYouY: 0
    // Nothing of Claude's yet after entry i: its robot is in the turn's own row. Not while Claude works on it, when
    // the robot is AskClaudeWorking's at the end
    function aloneAt(i) { return i === session.entries.length - 1 && session.live === "" && !working }
    // Claude's robot beside a turn's last answer (#5579): from the moment the answer begins it stays there, where it was
    // while Claude worked, rather than at the end under the coming text and then at the turn's top once it was done
    // (it dropped down and jumped back up). Not the running turn's while Claude works on after it (a step: the robot is
    // AskClaudeWorking's again), nor an entry's while the live answer after it is newer
    function botAt(i) {
        const es = session.entries
        if (i < 0 || i >= es.length || (es[i].kind !== "text" && es[i].kind !== "error")) return false
        for (let k = i + 1; k < es.length; k++) {
            if (es[k].kind === "you") return true
            if (es[k].kind === "text" || es[k].kind === "error") return false
        }
        // The last turn's: a request on its way (provisional) isn't in entries yet, so this answer is the turn's before
        return provisional || (session.live === "" && !(working && !answering))
    }
    // The turn of the request at entry i has an answer, whose robot it is (botAt): the turn's top has none then
    function answeredAt(i) {
        const es = session.entries
        for (let k = i + 1; k < es.length; k++) {
            if (es[k].kind === "you") return false
            if (es[k].kind === "text" || es[k].kind === "error") return true
        }
        return i >= 0 && session.live !== ""
    }
    // The robot beside the running turn's answer moves (nods as it types) while Claude works
    function botRunningAt(i) { return working && i > lastYou }
    readonly property string botMood: typing ? "type" : "look"
    // Claude works: the robot and its line at the end (#5555). Not while its card waits on your answer (the robot is
    // at the turn's top then), nor in the moment before a request sent rises in, where the robot pops in with it
    readonly property bool working: session.busy && !session.pendingCard && !(session.starting && !expecting)
    readonly property bool typing: session.live !== "" || revealer.active
    readonly property bool liveShown: session.live !== ""
    // The running turn's newest part is its answer (no step after it): the view stays at its first line (#3704), also
    // after it is written, until the turn is done; while Claude thinks or runs a tool it follows the end, the robot
    readonly property bool answering: {
        if (provisional) return false   // the newest text is the turn before's
        if (typing) return true
        const es = session.entries
        for (let i = es.length - 1; i >= 0 && es[i].kind !== "you"; i--) {
            if (es[i].kind === "text") return true
            if (es[i].kind === "step") return false
        }
        return false
    }
    // The newest step still running in this turn (tools may run side by side), its text and its tool's name
    readonly property var runningStep: {
        const es = session.entries
        for (let i = es.length - 1; i >= 0 && es[i].kind !== "you"; i--)
            if (es[i].kind === "step" && es[i].state === "run") return es[i]
        return null
    }
    readonly property string runningTool: runningStep ? runningStep.text || "" : ""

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
        // first line, so a long answer reads from its start instead of its end (#3704). While Claude works (thinks,
        // runs a tool) it follows the end, where the robot is, so the robot and its line are always in sight (#5555)
        property bool pinned: true
        // The running turn's answer only: a new request's turn has none yet, and the one before's first line held the
        // view there with the new request's robot under the card's edge (#5555)
        function answerTop() {
            if (t.provisional) return -1
            // In the content: liveAnswer's own y is only within its row (review: the view went to the top)
            if (t.liveShown) return liveAnswer.parent.y + liveAnswer.y
            const es = t.session.entries
            for (let i = es.length - 1; i >= 0 && es[i].kind !== "you"; i--)
                if (es[i].kind === "text") {
                    const it = entries.itemAt(i)
                    return it ? it.y : -1
                }
            return -1
        }
        function target() {
            const end = Math.max(0, contentHeight - height), a = t.working && !t.answering ? -1 : answerTop()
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
        // Already below where it follows (reading on in a done answer, which it holds at its first line): a ↓ that
        // took you back up would be the wrong way, so it glides on down to the end instead, and leaves you reading there
        function glideToEnd() {
            const end = Math.max(0, contentHeight - height), from = contentY
            const down = from > target() + 4
            const to = down ? end : target()
            if (Math.abs(to - from) < 2) { if (!down) toEnd(); return }
            contentY = Math.abs(to - from) > height * 2 ? to + (from < to ? -1 : 1) * height * 2 : from
            glide.to = to
            glide.down = down
            if (!down) pinned = true   // the button fades at once, as the kit's does
            glide.restart()
        }
        NumberAnimation {
            id: glide
            property bool down: false
            target: view; property: "contentY"; duration: 260; easing.type: Easing.OutCubic
            onFinished: if (!down) { view.toEnd(); view.pinned = true }
        }
        // At the content's very end there is nothing below for the ↓ to take you to (#5644). Not the same as pinned:
        // a done answer is held at its first line, so reading it to its end left the view unpinned and the ↓ over its
        // last line. Pinning there instead would take the view back up to that first line at the next change
        readonly property bool atEnd: contentY >= contentHeight - height - 2
        onContentYChanged: if (!glide.running && !placing && !(pinned && Math.abs(contentY - placedY) < 1)) pinned = Math.abs(contentY - target()) <= 4
        onContentHeightChanged: if (pinned && !glide.running) toEnd()
        onHeightChanged: if (pinned) toEnd()
        // Where it follows moves without the content's height changing: Claude starting to work, or done revealing
        Connections {
            target: t
            function onWorkingChanged() { if (view.pinned && !glide.running) view.toEnd() }
            function onAnsweringChanged() { if (view.pinned && !glide.running) view.toEnd() }
            function onProvisionalChanged() { if (view.pinned && !glide.running) view.toEnd() }
            function onLastYouChanged() { if (view.pinned && !glide.running) view.toEnd() }
        }
        // A request sent follows again, as the kit's threads do: you are back at the conversation's end
        Connections {
            target: t.session
            function onStartingChanged() { if (t.session.starting) { glide.stop(); view.pinned = true; view.toEnd() } }
        }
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
                        answered: visible && t.answeredAt(entry.index)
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
                        revealing: entry.index === t.revealAt && t.revealer.active
                        reveal: t.revealer
                        color: entry.kind === "error" ? Theme.warning : Theme.text
                        fontSize: t.fontSize - 1
                        bot: visible && t.botAt(entry.index)
                        botRunning: bot && t.botRunningAt(entry.index)
                        botMood: t.botMood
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
            // Shown by the session's live text itself: bound to liveAnswer.visible, which is false while this is
            // (an item's visible is its parents' too), it never showed once hidden, and the answer came only as an
            // entry once its block ended (#5579)
            Item {
                visible: t.liveShown
                width: t.width
                height: liveAnswer.implicitHeight + liveAnswer.y + 6
                AskClaudeAnswer {
                    id: liveAnswer
                    readonly property var last: t.session.entries.length ? t.session.entries[t.session.entries.length - 1] : null
                    thread: t
                    x: t.indent
                    y: last && last.kind === "step" ? 4 : 0
                    width: t.width - x
                    text: t.session.live.trim()
                    live: true
                    revealing: t.revealAt === t.session.entries.length && t.revealer.active
                    reveal: t.revealer
                    fontSize: t.fontSize - 1
                    waiting: working.shown
                    bot: true
                    botRunning: t.working
                    botMood: t.botMood
                }
            }
            // Claude's robot while it works, and its line (#5555): the last thing in the view. Not once its answer
            // begins: the robot is beside the answer then (botAt, #5579)
            Item {
                visible: t.working && !t.answering
                width: t.width
                height: visible ? working.implicitHeight : 0
                AskClaudeWorking {
                    id: working
                    width: parent.width
                    active: t.working
                    tool: t.runningTool
                    toolName: t.runningStep ? t.runningStep.name || "" : ""
                    toolId: t.runningStep ? String(t.runningStep.id || "") : ""
                    typing: t.typing
                    fontSize: t.fontSize - 3
                    // Its robot where an answer coming next begins, so it stays put as the text comes (#5579)
                    above: liveAnswer.y
                }
            }
            // The running turn's cards as Claude adds them, under the robot, so the robot is where the answer begins
            // (#5579); at its end they move under its answer (a "results" entry)
            // By its cards, not liveResults.visible, which its own hiding kept false (as liveAnswer's row, #5579)
            Item {
                visible: liveResults.cards.length > 0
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
                visible: t.hint && t.session.entries.length > 0 && !t.session.busy && !t.session.pendingCard && !t.revealer.active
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
            answered: !t.provisional && t.answeredAt(t.lastYou)
            working: t.working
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
        readonly property bool pinned: view.pinned || view.atEnd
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
