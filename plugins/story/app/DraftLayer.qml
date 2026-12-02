import QtQuick
import qs
import "Drafts.js" as Drafts

// Claude's drafts marked over the text being written (#4118): the editor's overlay (kit MarkdownEditor.overlay), so it
// knows the text only through the editor's own places (rectAt, positionAt) and changes it only through edit(), never
// how the editor draws it (#4092 may show the Markdown as a preview; this stays as it is).
//
// Each part of a draft gets a tinted card with a bar on its left, from its opening marker to its closing one, whose
// lines the editor leaves empty (hideComments, #4208), and on the opening marker's line Accept and Reject for the
// whole draft, at the card's top right. The draft line under the pointer, else the one the
// cursor is on, gets ✓ and ✕ in the margin beside it: that line accepted (plain text where it is, the draft going on
// after it) or rejected (gone). Their keys are StoryEditor's (draftKey). Drafts.js works out every change.
Item {
    id: marks
    required property var ed                  // the MarkdownEditor
    required property QtObject c
    clip: true                                // a part scrolled off doesn't draw over the title above the text

    readonly property var parts: Drafts.parts(ed.text)
    // Read by every binding that places something: the places move as the text, its scroll or its width do
    readonly property var moves: [ed.drawn, ed.scrollY, ed.columnWidth, width]

    // The draft line the margin's buttons are for: under the pointer (in the text or the margin), else the cursor's
    readonly property var pointed: hover.hovered && parts.length
        ? (moves, Drafts.at(ed.text, ed.positionAt(hover.point.position.x, hover.point.position.y))) : null
    readonly property var cursorAt: ed.focused && parts.length ? Drafts.at(ed.text, ed.cursor) : null
    readonly property var target: pointed && pointed.line >= 0 ? pointed : cursorAt && cursorAt.line >= 0 ? cursorAt : null

    // A line or the whole draft, accepted or rejected, as one step of ⌘Z; the keyboard back in the text after a click
    function line(at, accept) {
        const r = Drafts.line(ed.text, at.part, at.line, accept)
        if (r) ed.edit(r.changes, r.cursor)
    }
    function draft(id, accept) {
        const r = Drafts.draft(ed.text, id, accept)
        if (r) ed.edit(r.changes, r.cursor)
    }

    HoverHandler { id: hover }

    Repeater {
        model: marks.parts
        delegate: Item {
            id: card
            required property var modelData
            readonly property rect head: (marks.moves, marks.ed.rectAt(modelData.from))
            readonly property rect foot: (marks.moves, marks.ed.rectAt(modelData.to))
            // The markers' lines are unseen in the text (the editor's hideComments): the opening one is the card's
            // head, its room and 12 px more (the kit's COMMENT_ROOM) for the buttons; the closing one takes none but
            // those 12 px, of which the card ends a padding below the text
            readonly property int pad: 6
            x: marks.ed.columnX - 14
            y: head.y - pad
            width: marks.ed.columnWidth + 26
            height: foot.y - head.y + 2 * pad

            Rectangle {
                anchors.fill: parent
                radius: 8
                color: Qt.rgba(marks.c.primary.r, marks.c.primary.g, marks.c.primary.b, 0.07)
                border.width: 1
                border.color: Qt.rgba(marks.c.primary.r, marks.c.primary.g, marks.c.primary.b, 0.22)
            }
            Rectangle {
                x: 0; y: 6; width: 3; height: parent.height - 12; radius: 1.5
                color: marks.c.primary
            }
            // The whole draft, at the card's top right on its opening marker's line, as far from its top as its side
            Row {
                anchors.right: parent.right; anchors.rightMargin: 8
                y: 8
                spacing: 6
                DraftButton {
                    c: marks.c; strong: true
                    glyph: "check"; label: "Accept " + card.modelData.id
                    tip: "Accept the whole draft as your text"; keys: "⇧⌥⏎"
                    onClicked: marks.draft(card.modelData.id, true)
                }
                DraftButton {
                    c: marks.c; tint: marks.c.danger
                    glyph: "x"; label: "Reject"
                    tip: "Take the whole draft out"; keys: "⇧⌥⌫"
                    onClicked: marks.draft(card.modelData.id, false)
                }
            }
        }
    }

    // ✓ and ✕ for one line, in the margin left of the card
    Row {
        id: lineButtons
        readonly property rect at: marks.target
            ? (marks.moves, marks.ed.rectAt(Drafts.lines(marks.ed.text)[marks.target.line].start)) : Qt.rect(0, 0, 0, 0)
        visible: marks.target !== null
        x: Math.max(2, marks.ed.columnX - 18 - width)
        y: at.y + (at.height - height) / 2
        spacing: 2
        DraftButton {
            c: marks.c; glyph: "check"
            tip: "Accept this line"; keys: "⌥⏎"
            onClicked: if (marks.target) marks.line(marks.target, true)
        }
        DraftButton {
            c: marks.c; glyph: "x"; tint: marks.c.danger
            tip: "Reject this line"; keys: "⌥⌫"
            onClicked: if (marks.target) marks.line(marks.target, false)
        }
    }
}
