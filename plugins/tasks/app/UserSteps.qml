import QtQuick
import QtQuick.Shapes
import qs
import qs.kit

// The steps the user does themselves on a task's page (lib/steps.py, #4205), at the top of the note's column
// (NoteView, #4944): each with a box to tick and its command, if it has one, as a code block with a copy button (the
// kit's ClaudeReply, as in a reply: #4177). A session adds them (tasks_edit step) where its report alone went unseen;
// the Done asks about those not ticked. Hidden when there are none. Its text is the note's (size and line height,
// NoteView), so the two read as one page (Jari, #4455).
Column {
    id: root
    required property var c
    property var steps: []
    property bool done: false            // a done task's steps: shown, but its boxes stay as they are
    property real headGap: 14            // air over the heading: none at the top of the note's column (#4944)
    signal tick(int k, bool on)
    signal run(int k)                    // its command in a terminal: success ticks it (tasks quick run, #4492)
    readonly property real lineHeight: 1.35      // the note's (NoteView)
    // The middle of the first line's capitals, to set the box on (Jari, #4455): the first line's baseline is the
    // font's ascent down, with no share of the line height's extra above it (measured on a drawn box, #4829: the
    // old formula added half the extra, which the glyph box's own ink estimate happened to take back)
    FontMetrics { id: metrics; font.family: root.c.font; font.pixelSize: root.c.textSize }
    readonly property real capMiddle: metrics.ascent - metrics.tightBoundingRect("H").height / 2
    // A text's line box ends below its baseline by the font's descent and half the line height's extra: a step that
    // ends in its text has that much air under its words, one that ends in its command block none (#4463). The block
    // gets it below it, so the next step is as far whichever it follows, and the block as far from both.
    readonly property real textTail: metrics.descent + metrics.height * (lineHeight - 1) / 2
    visible: steps.length > 0
    spacing: 4                           // between steps, as between the note's list items

    Text {
        text: "Yours to do"
        // A heading as the note's (NoteView's "Note"), apart from the chips above it and as far from its steps (Jari,
        // #4455): the row's StepsChip still marks steps not ticked in the warning's tint
        topPadding: root.headGap
        bottomPadding: 8
        font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        color: root.c.title
    }
    Repeater {
        model: root.steps
        delegate: Column {
            id: step
            required property var modelData
            required property int index
            width: root.width
            spacing: 4
            bottomPadding: step.modelData.cmd ? Math.round(root.textTail) : 0
            Row {
                width: parent.width
                spacing: 10
                // The box is drawn, not a glyph: "square" and "square-check-big" had their ink in different places,
                // so a tick moved the box up 1-2 px (#4829), and the big check's tick was too small to see at a
                // glance. One rectangle, centred on the first line's capitals, filled with a tick when done.
                Rectangle {
                    id: box
                    readonly property bool on: !!step.modelData.done
                    anchors.top: parent.top; anchors.topMargin: Math.round(root.capMiddle - height / 2)
                    width: 16; height: 16; radius: 4
                    color: on ? root.c.primary : "transparent"
                    border.width: on ? 0 : 1.5
                    border.color: boxHover.hovered ? root.c.title : root.c.dim
                    // The tick is drawn too (#4845): the font's "check" ran past the box's corner, off centre, its
                    // stroke thin at that size. A path in the box's own units, centred on it, with an even stroke and
                    // round ends, and the curve renderer keeps it sharp at any scale.
                    Shape {
                        anchors.fill: parent
                        visible: box.on
                        preferredRendererType: Shape.CurveRenderer
                        ShapePath {
                            strokeColor: root.c.solid
                            strokeWidth: 2
                            fillColor: "transparent"
                            capStyle: ShapePath.RoundCap
                            joinStyle: ShapePath.RoundJoin
                            startX: 3.9; startY: 8.3
                            PathLine { x: 6.75; y: 11.15 }
                            PathLine { x: 12.1; y: 5.2 }
                        }
                    }
                    HoverHandler { id: boxHover; enabled: !root.done; cursorShape: Qt.PointingHandCursor }
                    TapHandler { enabled: !root.done; onTapped: root.tick(step.index, !step.modelData.done) }
                }
                // Selectable and copied with ⌘C, as the note and the thread (AppText, #4267); an address in it opens
                AppText {
                    width: parent.width - box.width - parent.spacing
                    c: root.c
                    content: step.modelData.text
                    links: true
                    onLinkActivated: link => Qt.openUrlExternally(link)
                    lineHeight: root.lineHeight
                    font.pixelSize: root.c.textSize
                    font.strikeout: !!step.modelData.done
                    color: step.modelData.done ? root.c.dim : root.c.text
                }
            }
            ClaudeReply {
                visible: !!step.modelData.cmd
                x: box.width + 10
                width: parent.width - x
                c: root.c
                textSize: root.c.textSize
                codeWrap: TextEdit.WrapAtWordBoundaryOrAnywhere
                text: step.modelData.cmd ? "```\n" + step.modelData.cmd + "\n```" : ""
            }
            AppButton {
                visible: !!step.modelData.cmd && !step.modelData.done && !root.done
                x: box.width + 10
                c: root.c
                quiet: true
                glyph: "terminal"
                label: "Run"
                tip: "In a terminal: success ticks it"
                onClicked: root.run(step.index)
            }
        }
    }
}
