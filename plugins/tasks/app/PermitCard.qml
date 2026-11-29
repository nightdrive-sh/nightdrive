import QtQuick
import qs

// What Claude waits for in a turn (permit.py), over the message field. Something its auto mode would ask: the tool
// and what it would run, with Allow and Deny. A question with choices (AskUserQuestion, #3868): each question with
// its options as buttons; one question is answered by its option's click, several by Send once each has one. Skip
// lets Claude go on without a choice (the user may write instead). The turn waits until one is pressed.
Rectangle {
    id: card
    required property var c
    property var ask: null              // { tool, input } (runs.asking)
    signal answered(bool allow, var chosen)     // chosen: a question's answers, one per question in order

    readonly property var questions: ask && ask.tool === "AskUserQuestion" ? ((ask.input || {}).questions || []) : []
    property var picked: []             // per question: the labels picked
    onAskChanged: picked = questions.map(() => [])

    visible: ask !== null
    height: visible ? col.implicitHeight + 28 : 0
    radius: 12
    color: Qt.rgba(tone.r, tone.g, tone.b, 0.1)
    border.width: 1
    border.color: Qt.rgba(tone.r, tone.g, tone.b, 0.45)
    readonly property color tone: questions.length ? c.accent : c.warning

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
    function send() { if (ready()) answered(true, picked.map(p => p.join(", "))) }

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
        Text {
            visible: !card.questions.length
            width: parent.width
            text: card.what(card.ask)
            textFormat: Text.PlainText
            wrapMode: Text.WrapAnywhere
            maximumLineCount: 6
            elide: Text.ElideRight
            font.family: card.c.mono; font.pixelSize: 12
            color: card.c.accent
        }
        Repeater {
            model: card.questions
            delegate: Column {
                id: q
                required property var modelData
                required property int index
                width: col.width
                spacing: 6
                Text {
                    width: parent.width
                    text: q.modelData.question || ""
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    font.family: card.c.font; font.pixelSize: 13
                    color: card.c.text
                }
                // The pictures it names (/tmp/… screenshots), shown big on a click (#3893)
                FileRefs { width: parent.width; c: card.c; text: q.modelData.question || "" }
                Flow {
                    width: parent.width
                    spacing: 8
                    Repeater {
                        model: q.modelData.options || []
                        delegate: Button {
                            required property var modelData
                            c: card.c
                            text: modelData.label || ""
                            strong: (card.picked[q.index] || []).includes(modelData.label)
                            onClicked: card.pick(q.index, modelData.label)
                        }
                    }
                }
            }
        }
        Row {
            spacing: 10
            Button {
                visible: !card.questions.length
                c: card.c; strong: true; glyph: "check"; text: "Allow"; onClicked: card.answered(true, [])
            }
            Button {
                visible: card.questions.length > 1 || card.questions.some(q => q.multiSelect)
                c: card.c; strong: card.ready(); glyph: "send"; text: "Send"; onClicked: card.send()
            }
            Button {
                c: card.c; glyph: "x"; text: card.questions.length ? "Skip" : "Deny"
                onClicked: card.answered(false, [])
            }
        }
    }
}
