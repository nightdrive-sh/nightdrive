import QtQuick
import qs
import qs.kit
import "Markdown.js" as Markdown
import "PermitInput.js" as PermitInput

// What Claude waits for in a turn (permit.py), over the message field. Something its auto mode would ask: the tool
// and what it would run, with Allow and Deny. A question with choices (AskUserQuestion, #3868): each question with
// its options as buttons; one question is answered by its option's click, several by Send once each has one (a multiple
// choice may have none: it is answered with noneWords, #5737), or by
// what is written in the message field (shell.qml send). The turn waits until one is pressed.
// The keys reach its buttons too (#3947): → from a task's page (takeKeys) frames the first, ↓ ↑ j k (and ← → h l Tab)
// move between them (#5392), ↓ past the last goes on to the message field, where your own words answer (Other), and ↑
// there comes back; Esc, or ↑ ← from the first, back to the window. Space presses the framed one: an option of a
// multiple choice is picked or unpicked; ⏎ answers with what is picked (the framed option picked first when its question
// has none; with questions still open, to the next one's first option instead). On Allow and Deny only Space does (#4056):
// an Enter meant for something else allowed or denied a tool call.
// Allow for this session (#4956), between them where the ask names a kind (its session, permit.py): the same kind goes
// through for the rest of the session without a card, said under the input. Its answer is allow "session".
// What Allow allows is all there to read (#4705): the whole input (PermitInput.js), four lines of it until Show all,
// which says how many more there are; shown all, it scrolls past bodyMax.
// Above the input, what it is for in words (#5530, PermitInput.heading and title): a Bash call's description is the
// card's title, and the command under it is small, its first lines until Show all or a click on them.
// No higher than maxHeight (#5678): five questions grew over the pane's title and the window's buttons. Past it the
// card scrolls inside itself, and the framed button is brought into sight.
Rectangle {
    id: card
    required property var c
    property var ask: null              // { tool, input, session? } (runs.asking)
    // allow: true, false or "session" (Allow for this session). chosen: a question's answers, one per question in order. request: the id of the ask shown (ask.id), which the
    // answer names: a card gone meanwhile (answered on the phone, timed out) mustn't allow the next ask (#4705)
    signal answered(var allow, var chosen, string request)
    signal leave()                      // Esc, or ← on the first button: the keys back to the window
    signal toField()                    // ↓: the keys on to the message field
    property real bodyMax: 24 * fontMetrics.lineSpacing     // the input shown all: its height at most, then it scrolls
    property real maxHeight: Infinity   // the whole card's: the room its pane has for it
    property bool refsOnly: false       // ClaudeReply's: a question's links, an app's own alone (#5133)
    property var refs: null
    property var refDone: null          // ClaudeReply's: the names in a question are pills, as in the replies (#6371)
    signal openRef(string id)
    property bool expanded: false       // Show all pressed: the whole input, not its first lines
    onExpandedChanged: if (!expanded) view.contentY = 0    // its first lines again, whatever the heights
    readonly property int shortLines: 4
    readonly property int hiddenLines: Math.max(0, command.lineCount - shortLines)

    // Its buttons in the keys' order: each question's options, then Send, or Allow and Deny
    readonly property var keyButtons: {
        const out = []
        questions.forEach((q, qi) => (q.options || []).forEach(o => out.push({ q: qi, label: o.label || "" })))
        if (questions.length > 1 || questions.some(q => q.multiSelect)) out.push({ act: "send" })
        if (ask && !questions.length) {
            out.push({ act: "allow" })
            if (sessionKind) out.push({ act: "session" })
            out.push({ act: "deny" })
        }
        // Last, though drawn above them: it comes and goes as the card's width wraps the input, and before them it
        // would move Allow under a framed Deny, for Space to press (#4705)
        if (ask && !questions.length && hiddenLines > 0) out.push({ act: "more" })
        return out
    }
    property int keyAt: -1              // the framed button's place in keyButtons; -1: the keys are elsewhere
    // An option's place in keyButtons, from its question's and its own
    function optionAt(qi, oi) {
        let n = oi
        for (let i = 0; i < qi; i++) n += (questions[i].options || []).length
        return n
    }
    function actionAt(act) { return keyButtons.findIndex(b => b.act === act) }
    // The keys to its first button; false when there is no card
    // last: its last button, as ↑ from the message field comes back to it (#5392)
    readonly property bool hasKeys: keyItem.focus     // the keys are here, a button framed or not, in front or not
    function takeKeys(last) {
        if (!visible || !keyButtons.length) return false
        keyAt = last ? keyButtons.length - 1 : 0
        scroll.showFramed()                 // the first may be framed still, scrolled out of sight by hand
        keyItem.forceActiveFocus()
        return true
    }
    function pressKey() {
        const b = keyButtons[keyAt]
        if (!b || sending) return
        if (b.act === "send") send()
        else if (b.act === "more") expanded = !expanded
        else if (b.act === "allow") reply(true, [])
        else if (b.act === "session") reply("session", [])
        else if (b.act === "deny") reply(false, [])
        else pick(b.q, b.label)
    }
    // ⏎ (#5392): one question, one choice: the framed option, sent. Otherwise the framed option is picked when its
    // question has nothing picked yet, and then the answers go once every question has one; while one has none, a
    // multiple choice too, the keys go on to its first option rather than send half an answer. Send, Show all: pressed
    function enterKey() {
        const b = keyButtons[keyAt]
        if (!b || sending) return
        if (b.act !== undefined) { pressKey(); return }
        if (questions.length === 1 && !questions[0].multiSelect) { pick(b.q, b.label); return }
        if (!(picked[b.q] || []).length) pick(b.q, b.label)
        const open = picked.findIndex(p => !p.length)
        if (open >= 0) keyAt = optionAt(open, 0)
        else send()
    }
    // Answered, the card goes: the keys go back to the window rather than nowhere
    onVisibleChanged: if (!visible && hasKeys) { keyAt = -1; leave() }
    // A key while its buttons have the keys: true when it was one of these; the rest (x, ?, 1–9 …) go on to the window's
    function key(e) {
        const k = e.key, t = e.text
        if (e.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) return false
        // ↓ j past the last button: the message field, whose words are the answer of your own (Other, #5392)
        if (k === Qt.Key_Down || t === "j") {
            if (keyAt < keyButtons.length - 1) keyAt++
            else if (!e.isAutoRepeat) toField()    // a held j stops at the last button, not typing j's in the field
        }
        else if (k === Qt.Key_Right || k === Qt.Key_Tab || t === "l") keyAt = Math.min(keyButtons.length - 1, keyAt + 1)
        else if (k === Qt.Key_Left || k === Qt.Key_Backtab || k === Qt.Key_Up || t === "h" || t === "k") {
            if (keyAt > 0) keyAt--
            else leave()
        }
        else if (k === Qt.Key_Escape) leave()
        else if (k === Qt.Key_Space) pressKey()
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) { if (questions.length && !e.isAutoRepeat) enterKey() }
        else if (t === "m" || t === "i") toField()
        else return false
        return true
    }
    Item {
        id: keyItem
        // focus and not activeFocus: another window in front doesn't take the keys' place here, which the keys come back
        // to, and by which a window narrowed by that other one keeps the card in sight (Tasks, #6339)
        onFocusChanged: if (!focus) card.keyAt = -1
        Keys.onPressed: e => { if (card.key(e)) e.accepted = true }
    }

    // What Allow for this session would allow ("Bash: tasks edit …"), "" when the ask has no such answer
    readonly property string sessionKind: ask && !questions.length ? (ask.session || "") : ""
    readonly property var questions: ask && ask.tool === "AskUserQuestion" ? ((ask.input || {}).questions || []) : []
    property var picked: []             // per question: the labels picked
    // Nothing starts picked: a recommended option shown filled looked chosen, so it was clicked again (Jari, #3885).
    // Filled is what is picked; the recommended one has the theme colour's edge until then
    // Pressed, the card answers at once (Jari, #3885): Send turns into a spinner and the buttons rest until the turn
    // takes the answer and the card goes (a new ask starts it afresh)
    property bool sending: false
    function reply(allow, chosen) {
        if (sending || !ask) return
        sending = true
        answered(allow, chosen, ask.id || "")
    }
    // The answer didn't go (ssh cut, an error): the buttons work again, as the same ask stays (#4773)
    function failed() { sending = false }
    // A new ask, not the same one read again: the runs are read every 2 s and each read gives a new object, which reset
    // the picks (and would reset the spinner) while the user was choosing
    readonly property string askKey: ask ? JSON.stringify(ask) : ""
    onAskKeyChanged: {
        sending = false
        expanded = false
        view.contentY = 0                   // a new input from its start, the short view too
        touch.stop()
        scroll.contentY = 0
        // The next question, with the keys still on the card: its first button. None while another window is in front:
        // a Space meant for the ask before it, on coming back, would allow this one
        if (keyAt >= 0) keyAt = keyItem.activeFocus ? 0 : -1
        picked = questions.map(() => [])
    }

    visible: ask !== null
    height: visible ? Math.min(col.implicitHeight + 28, maxHeight) : 0
    radius: 12
    // In the theme's colour, not its accent, which some themes make nearly grey (Jari, #3885: more colourful)
    color: Qt.rgba(tone.r, tone.g, tone.b, 0.08)      // a touch darker than 0.14 (Jari)
    border.width: 1
    border.color: Qt.rgba(tone.r, tone.g, tone.b, 0.6)
    readonly property color tone: questions.length ? c.primary : c.warning

    function pick(qi, label) {
        const q = questions[qi]
        const now = picked.slice()
        const had = now[qi] || []
        now[qi] = q.multiSelect ? (had.includes(label) ? had.filter(l => l !== label) : had.concat([label])) : [label]
        picked = now
        if (questions.length === 1 && !q.multiSelect) send()
    }
    // A multiple choice with nothing picked is answered too (#5737), in words: Claude can't tell an empty answer from
    // one that went missing, and the CLI and Companion refuse it. Companion's question.js says the same
    readonly property string noneWords: "None of these"
    function ready() { return questions.length > 0 && questions.every((q, i) => q.multiSelect || (picked[i] || []).length > 0) }
    function send() { if (ready()) reply(true, picked.map(p => p.join(", ") || noneWords)) }

    // All of the card, scrolled when it is higher than maxHeight. Inside the edge line, so what scrolls doesn't cover it
    Flickable {
        id: scroll
        anchors.fill: parent; anchors.margins: 1
        contentHeight: col.implicitHeight + 26
        readonly property bool scrolls: contentHeight > height + 0.5
        clip: scrolls
        interactive: scrolls
        boundsBehavior: Flickable.StopAtBounds
        acceptedButtons: Qt.NoButton        // a press and drag selects a question's text
        TouchScroll { id: touch; view: scroll; enabled: scroll.scrolls }

        // The framed button, told by its KeyFrame, and what is read with it (its question, for its first option)
        property Item framed: null
        property Item framedFrom: null
        // Now, and once the card has been laid out (a new ask's first button)
        function frame(button, from) { framed = button; framedFrom = from; showFramed(); Qt.callLater(showFramed) }
        function showFramed() {
            if (!framed || card.keyAt < 0) return
            const room = 13                 // the card's own padding, so the frame isn't at the very edge
            const end = Math.max(0, contentHeight - height)
            const y = framed.mapToItem(contentItem, 0, 0).y
            const from = framedFrom ? framedFrom.mapToItem(contentItem, 0, 0).y : y
            let to = contentY
            if (from - room < to) to = from - room
            // Its bottom wins over its question's top, when both don't fit
            if (y + framed.height + room > to + height) to = y + framed.height + room - height
            // The last one: to the card's end, where the line about Other is
            const b = card.keyButtons[card.keyAt]
            if (card.keyAt === card.keyButtons.length - 1 && b && b.act !== "more" && y - room >= end) to = end
            to = Math.max(0, Math.min(end, to))
            if (Math.abs(to - contentY) < 0.5) return
            touch.stop()                    // a glide would take it on from there
            cancelFlick()
            contentY = to
        }
        // The pane made lower, or the card laid out anew: the framed one stays in sight, and no empty room at the end
        function settle() {
            contentY = Math.max(0, Math.min(contentY, contentHeight - height))
            Qt.callLater(showFramed)
        }
        onHeightChanged: settle()
        onContentHeightChanged: settle()

        Column {
            id: col
            x: 15; y: 13             // 16 and 14 from the card's edge
            width: scroll.width - 30
            spacing: 10
            // What it is for in words first (#5530): the kind of thing it asks, small, then what it does as the title (a
            // Bash call's description, the file, the app's tool), and only then the input it would run, in small mono
            Row {
                spacing: 8
                width: parent.width
                Text {
                    id: glyph
                    textFormat: Text.PlainText
                    anchors.verticalCenter: parent.verticalCenter
                    text: Icons.g(card.questions.length ? "message-circle-question" : "shield-alert")
                    font.family: Icons.familyLight; font.pixelSize: 15
                    color: card.tone
                }
                Text {
                    width: parent.width - glyph.width - parent.spacing
                    textFormat: Text.PlainText
                    anchors.verticalCenter: parent.verticalCenter
                    elide: Text.ElideRight
                    text: card.questions.length ? "Claude asks" : PermitInput.heading(card.ask)
                    font.family: card.c.font
                    font.pixelSize: card.questions.length ? Theme.size.body : Theme.size.small
                    font.weight: card.questions.length ? Theme.weight.demibold : Font.Normal
                    color: card.questions.length ? card.c.title : card.c.dim
                }
            }
            // Wrapped, at most three lines: Claude's own words, while what Allow allows is all in the input under it
            Text {
                visible: !card.questions.length
                width: parent.width
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                maximumLineCount: 3
                elide: Text.ElideRight
                text: PermitInput.title(card.ask)
                font.family: card.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                color: card.c.title
            }
            // Selectable (AppText, #3936), so a command can be copied. Its first lines until Show all; then all of it, scrolled
            // past bodyMax (the wheel, the touchpad): a TextEdit can't elide, so a cut is said below it, never silent
            Flickable {
                id: view
                visible: !card.questions.length
                width: parent.width
                height: Math.min(command.implicitHeight, card.expanded ? Math.max(card.bodyMax, card.shortLines * fontMetrics.lineSpacing)
                                                                       : card.shortLines * fontMetrics.lineSpacing)
                contentHeight: command.implicitHeight
                clip: true
                interactive: card.expanded && contentHeight > height
                boundsBehavior: Flickable.StopAtBounds
                onHeightChanged: if (!card.expanded) contentY = 0
                AppText {
                    id: command
                    width: view.width - (bar.visible ? 10 : 0)
                    c: card.c
                    content: PermitInput.text(card.ask)
                    wrapMode: TextEdit.WrapAnywhere
                    font.family: card.c.mono; font.pixelSize: Theme.size.small
                    color: card.c.accent
                    FontMetrics { id: fontMetrics; font: command.font }
                }
                // A click on the cut input shows it all (#5530); shown all, the text is selectable again
                MouseArea {
                    anchors.fill: parent
                    visible: !card.expanded && card.hiddenLines > 0
                    cursorShape: Qt.PointingHandCursor
                    onClicked: card.expanded = true
                }
                // Where the view is in a long input: it scrolls
                Rectangle {
                    id: bar
                    visible: card.expanded && view.contentHeight > view.height
                    x: view.width - 4; width: 4; radius: 2
                    y: view.contentY + view.height * view.visibleArea.yPosition
                    height: Math.max(20, view.height * view.visibleArea.heightRatio)
                    color: Qt.rgba(card.tone.r, card.tone.g, card.tone.b, 0.6)
                }
            }
            // How much is cut, and Show all; or Show less
            AppButton {
                visible: !card.questions.length && card.hiddenLines > 0
                c: card.c
                glyph: card.expanded ? "chevron-up" : "chevron-down"
                label: card.expanded ? "Show less" : "Show all: " + card.hiddenLines + " more line" + (card.hiddenLines === 1 ? "" : "s")
                onClicked: card.expanded = !card.expanded
                KeyFrame { scroller: scroll; keyed: card.keyAt >= 0 && card.keyAt === card.actionAt("more") }
            }
            Repeater {
                model: card.questions
                delegate: Column {
                    id: q
                    required property var modelData
                    required property int index
                    width: col.width
                    // Each question with its buttons reads as one group (Jari, #3909): close to its own buttons, well
                    // apart from the previous question's (col's 10 plus this)
                    spacing: 6
                    topPadding: index > 0 ? 10 : 0
                    // As Claude's reply reads (its Markdown, addresses open in the browser, #3984), at the text's size
                    // (Jari, #3885); a command written inline becomes a block with a copy button (#4153)
                    ClaudeReply {
                        width: parent.width
                        c: card.c
                        refsOnly: card.refsOnly
                        refs: card.refs
                        refDone: card.refDone
                        onOpenRef: id => card.openRef(id)
                        text: Markdown.liftCommands(q.modelData.question || "")
                    }
                    // The pictures it names (/tmp/… screenshots), shown big on a click (#3893)
                    AppFileRefs { width: parent.width; c: card.c; text: card.refsOnly ? "" : q.modelData.question || "" }
                    Flow {
                        width: parent.width
                        spacing: 8
                        Repeater {
                            model: q.modelData.options || []
                            delegate: AppButton {
                                large: true
                                required property var modelData
                                required property int index
                                c: card.c
                                label: modelData.label || ""
                                // The one picked filled; the rest tinted, the recommended one edged in the theme's colour
                                strong: (card.picked[q.index] || []).includes(modelData.label)
                                tinted: !strong
                                border.width: !strong && /\(Recommended\)/.test(modelData.label || "") ? 1.5 : 0
                                border.color: card.c.primary
                                // A one-question card sends on the click: the picked option spins as Send does
                                // A multiple choice's options are boxes, ticked when picked (#5392): which are picked
                                // shows apart from the keys' frame
                                glyph: card.sending && strong ? "loader-circle"
                                     : q.modelData.multiSelect ? (strong ? "square-check-big" : "square") : ""
                                busy: card.sending && strong
                                enabled: !card.sending
                                onClicked: card.pick(q.index, modelData.label)
                                KeyFrame { scroller: scroll; keyed: card.keyAt === card.optionAt(q.index, parent.index)
                                       from: parent.index ? null : q.index ? q : col }
                            }
                        }
                    }
                }
            }
            Row {
                spacing: 10
                topPadding: card.questions.length ? 10 : 0     // Send apart from the last question's options (Jari, #3885)
                AppButton {
                    large: true
                    visible: !card.questions.length
                    c: card.c; strong: true; glyph: card.sending ? "loader-circle" : "check"; busy: card.sending
                    label: "Allow"; enabled: !card.sending; onClicked: card.reply(true, [])
                    KeyFrame { scroller: scroll; keyed: card.keyAt >= 0 && card.keyAt === card.actionAt("allow") }
                }
                // Allow for this session: what it allows is said below the buttons
                AppButton {
                    large: true
                    visible: card.sessionKind !== ""
                    c: card.c; tinted: true; glyph: "check-check"
                    label: "Allow for this session"; enabled: !card.sending; onClicked: card.reply("session", [])
                    KeyFrame { scroller: scroll; keyed: card.keyAt >= 0 && card.keyAt === card.actionAt("session") }
                }
                AppButton {
                    large: true
                    visible: card.questions.length > 1 || card.questions.some(q => q.multiSelect)
                    c: card.c; strong: card.ready(); glyph: card.sending ? "loader-circle" : "send"; busy: card.sending
                    label: card.sending ? "Sending…" : "Send"; onClicked: card.send()
                    KeyFrame { scroller: scroll; keyed: card.keyAt >= 0 && card.keyAt === card.actionAt("send") }
                }
                // Deny for a permission; a question has none (Jari, #3885): Skip only said no, and what is written in the
                // message field answers it (shell.qml send)
                AppButton {
                    large: true
                    visible: !card.questions.length
                    c: card.c; glyph: "x"; label: "Deny"
                    // c.hover is the card's own shade nearly: the theme colour, stronger, shows on it (Jari, #3885)
                    hoverColor: Qt.rgba(card.tone.r, card.tone.g, card.tone.b, 0.28)
                    enabled: !card.sending; onClicked: card.reply(false, [])
                    KeyFrame { scroller: scroll; keyed: card.keyAt >= 0 && card.keyAt === card.actionAt("deny") }
                }
            }
            // What Allow for this session lets through without asking; anything else still asks
            Text {
                visible: card.sessionKind !== ""
                width: parent.width
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                text: "Without asking for the rest of this session: " + card.sessionKind
                font.family: card.c.font; font.pixelSize: Theme.size.small
                color: card.c.dim
            }
            // Other (#5392): what is written in the message field answers instead, said here as the field is the card's
            // last stop for the keys
            Text {
                visible: card.questions.length > 0
                width: parent.width
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                text: card.keyAt >= 0 ? "Other: ↓ from the last button to the field below, to answer in your own words"
                                      : "Other: write your own answer in the field below"
                font.family: card.c.font; font.pixelSize: Theme.size.small
                color: card.c.dim
            }
        }
    }
    // Where the card is in its scroll, and that there is more of it
    Rectangle {
        visible: scroll.scrolls
        x: parent.width - 8; width: 4; radius: 2
        readonly property real track: scroll.height - 16
        readonly property real part: Math.min(1, scroll.height / Math.max(1, scroll.contentHeight))
        height: Math.max(24, track * part)
        y: 9 + (track - height) * Math.min(1, scroll.contentY / Math.max(1, scroll.contentHeight - scroll.height))
        color: Qt.rgba(card.tone.r, card.tone.g, card.tone.b, 0.6)
    }

    // The keys' button: a ring around it, a little apart, so a filled or tinted button shows it. In the titles' bright
    // colour, not the theme's: the recommended option's edge is the theme's, and two such rings read as two framed (#5392)
    component KeyFrame: Rectangle {
        property bool keyed: false
        property var scroller: null             // the card's scroll, told which button to bring into sight
        property Item from: null                // what is shown with it, from its top
        onKeyedChanged: if (keyed) scroller.frame(parent, from)
        visible: keyed
        anchors.fill: parent; anchors.margins: -4
        radius: height / 2
        color: "transparent"
        border.width: 2
        border.color: parent.c.title            // its button's look: an inline component doesn't see card
    }
}
