import QtQuick
import qs
import qs.kit

// What Claude waits for in a turn (permit.py), over the message field. Something its auto mode would ask: the tool
// and what it would run, with Allow and Deny. A question with choices (AskUserQuestion, #3868): each question with
// its options as buttons; one question is answered by its option's click, several by Send once each has one, or by
// what is written in the message field (shell.qml send). The turn waits until one is pressed.
Rectangle {
    id: card
    required property var c
    property var ask: null              // { tool, input } (runs.asking)
    signal answered(bool allow, var chosen)     // chosen: a question's answers, one per question in order

    readonly property var questions: ask && ask.tool === "AskUserQuestion" ? ((ask.input || {}).questions || []) : []
    property var picked: []             // per question: the labels picked
    // Nothing starts picked: a recommended option shown filled looked chosen, so it was clicked again (Jari, #3885).
    // Filled is what is picked; the recommended one has the theme colour's edge until then
    // Pressed, the card answers at once (Jari, #3885): Send turns into a spinner and the buttons rest until the turn
    // takes the answer and the card goes (a new ask starts it afresh)
    property bool sending: false
    function reply(allow, chosen) { if (sending) return; sending = true; answered(allow, chosen) }
    // A new ask, not the same one read again: the runs are read every 2 s and each read gives a new object, which reset
    // the picks (and would reset the spinner) while the user was choosing
    readonly property string askKey: ask ? JSON.stringify(ask) : ""
    onAskKeyChanged: {
        sending = false
        picked = questions.map(() => [])
    }

    visible: ask !== null
    height: visible ? col.implicitHeight + 28 : 0
    radius: 12
    // In the theme's colour, not its accent, which some themes make nearly grey (Jari, #3885: more colourful)
    color: Qt.rgba(tone.r, tone.g, tone.b, 0.08)      // a touch darker than 0.14 (Jari)
    border.width: 1
    border.color: Qt.rgba(tone.r, tone.g, tone.b, 0.6)
    readonly property color tone: questions.length ? c.primary : c.warning

    // The part of the input that says what it does: a command, a file, a page; else the input itself, short
    function what(a) {
        if (!a) return ""
        const i = a.input || {}
        return i.command || i.file_path || i.path || i.url || i.pattern || JSON.stringify(i).slice(0, 400)
    }

    function pick(qi, label) {
        const q = questions[qi]
        const now = picked.slice()
        const had = now[qi] || []
        now[qi] = q.multiSelect ? (had.includes(label) ? had.filter(l => l !== label) : had.concat([label])) : [label]
        picked = now
        if (questions.length === 1 && !q.multiSelect) send()
    }
    function ready() { return questions.length > 0 && picked.every(p => p.length > 0) }
    function send() { if (ready()) reply(true, picked.map(p => p.join(", "))) }

    Column {
        id: col
        x: 16; y: 14
        width: parent.width - 32
        spacing: 10
        Row {
            spacing: 8
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: Icons.g(card.questions.length ? "message-circle-question" : "shield-alert")
                font.family: Icons.familyLight; font.pixelSize: 15
                color: card.tone
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: card.questions.length ? "Claude asks" : "Claude wants to use " + (card.ask ? card.ask.tool : "")
                font.family: card.c.font; font.pixelSize: 13; font.weight: Font.DemiBold
                color: card.c.title
            }
        }
        // Selectable (AppText, #3936), so a command can be copied; six lines at most, cut there (a TextEdit can't elide)
        AppText {
            id: command
            visible: !card.questions.length
            width: parent.width
            height: Math.min(implicitHeight, 6 * fontMetrics.lineSpacing)
            clip: true
            c: card.c
            content: card.what(card.ask)
            wrapMode: TextEdit.WrapAnywhere
            font.family: card.c.mono; font.pixelSize: 12
            color: card.c.accent
            FontMetrics { id: fontMetrics; font: command.font }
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
                AppText {
                    width: parent.width
                    c: card.c
                    content: q.modelData.question || ""
                    font.pixelSize: 14     // a step up from 13 (Jari, #3885)
                    lineHeight: 1.3
                    color: card.c.text
                }
                // The pictures it names (/tmp/… screenshots), shown big on a click (#3893)
                FileRefs { width: parent.width; c: card.c; text: q.modelData.question || "" }
                Flow {
                    width: parent.width
                    spacing: 8
                    Repeater {
                        model: q.modelData.options || []
                        delegate: AppButton {
                            large: true
                            required property var modelData
                            c: card.c
                            label: modelData.label || ""
                            // The one picked filled; the rest tinted, the recommended one edged in the theme's colour
                            strong: (card.picked[q.index] || []).includes(modelData.label)
                            tinted: !strong
                            border.width: !strong && /\(Recommended\)/.test(modelData.label || "") ? 1.5 : 0
                            border.color: card.c.primary
                            // A one-question card sends on the click: the picked option spins as Send does
                            glyph: card.sending && strong ? "loader-circle" : ""
                            busy: card.sending && strong
                            enabled: !card.sending
                            onClicked: card.pick(q.index, modelData.label)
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
            }
            AppButton {
                large: true
                visible: card.questions.length > 1 || card.questions.some(q => q.multiSelect)
                c: card.c; strong: card.ready(); glyph: card.sending ? "loader-circle" : "send"; busy: card.sending
                label: card.sending ? "Sending…" : "Send"; onClicked: card.send()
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
            }
        }
    }
}
