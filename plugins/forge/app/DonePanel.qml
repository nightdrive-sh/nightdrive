import QtQuick
import qs
import qs.kit

// A print that got ready: its picture, what it took, and how it came out, which goes to its history. ← → pick
// the answer, ⏎ keeps it, p keeps it and prints again; Esc leaves it unanswered, and it isn't asked again.
AppPanel {
    id: panel
    required property var store
    required property var actions
    readonly property var p: actions.finished
    readonly property var last: p ? p.last : null
    visible: p !== null
    cardWidth: 560
    spacing: 14
    onVisibleChanged: if (visible) {
        answer.picked = last.rating && last.rating !== "none" ? last.rating : "yes"
        words.text = last.note || ""
        answer.forceActiveFocus()
    }
    onOutsideTapped: later()
    function later() { actions.rated("", "", false) }
    function keep(again) { actions.rated(answer.picked, answer.picked === "other" ? words.text.trim() : "", again) }
    Keys.onPressed: k => {
        if (k.key === Qt.Key_Escape) later()
        else if (k.key === Qt.Key_Return || k.key === Qt.Key_Enter) keep(false)
        else if (k.text === "p") keep(true)
        else return
        k.accepted = true
    }

    Column {
        width: parent.width
        spacing: 5
        Text {
            width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
            text: panel.last ? panel.p.name + (panel.last.copies > 1 ? " × " + panel.last.copies : "") + " is ready" : ""
            font.family: panel.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium; color: panel.c.title
        }
        Text {
            width: parent.width; wrapMode: Text.Wrap
            text: panel.last ? [panel.store.duration(panel.last.seconds), panel.store.grams(panel.last.grams) + " of " + panel.store.materialName(panel.last.material)].join("  ·  ") : ""
            font.family: panel.c.font; font.pixelSize: Theme.size.body; color: panel.c.dim
        }
    }
    CameraView {
        visible: picture !== ""
        width: parent.width; height: Math.min(width * ratio, panel.height * 0.4)
        c: panel.c
        picture: panel.p && panel.p.picture || ""
    }
    AppChips {
        id: answer
        width: parent.width
        c: panel.c
        label: "Did it come out right?"
        options: [{ id: "yes", name: "Yes" }, { id: "loose", name: "Came loose" }, { id: "stringy", name: "Stringy" },
                  { id: "overhangs", name: "Rough overhangs" }, { id: "weak", name: "Too weak" }, { id: "size", name: "Wrong size" },
                  { id: "other", name: "Something else…" }]
        onAccepted: if (picked === "other" && !words.input.activeFocus && !words.text) words.input.forceActiveFocus(); else panel.keep(false)
        onEscaped: panel.later()
    }
    AppField {
        id: words
        visible: answer.picked === "other"
        width: parent.width
        c: panel.c
        label: "What went wrong"
        onAccepted: panel.keep(false)
        onEscaped: answer.forceActiveFocus()
    }
    // The kit's answers, as Files' Print panel's (#4927): large pills with their keys as caps
    Flow {
        width: parent.width
        spacing: 8
        AppButton { c: panel.c; large: true; strong: true; panelAnswer: true; glyph: "check"; label: "Done"; cap: "⏎"; onClicked: panel.keep(false) }
        AppButton { c: panel.c; large: true; panelAnswer: true; glyph: "printer"; label: "Print again"; cap: "p"; onClicked: panel.keep(true) }
        AppButton { c: panel.c; large: true; quiet: true; panelAnswer: true; label: "Not now"; cap: "Esc"; onClicked: panel.later() }
    }
}
