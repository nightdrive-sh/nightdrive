import QtQuick
import qs
import qs.kit

// The steps the user does themselves on a task's page (lib/steps.py, #4205), under its heading: each with a box to
// tick and its command, if it has one, as a code block with a copy button (the kit's ClaudeReply, as in a reply:
// #4177). A session adds them (tasks_edit step) where its report alone went unseen; the Done asks about those not
// ticked. Hidden when there are none. Its text is the note's (size and line height, NoteView), so the two read as one
// page (Jari, #4455).
Column {
    id: root
    required property var c
    property var steps: []
    property bool done: false            // a done task's steps: shown, but its boxes stay as they are
    signal tick(int k, bool on)
    readonly property real lineHeight: 1.35      // the note's (NoteView)
    // One line's height at it, to set the box on the first line's middle
    FontMetrics { id: metrics; font.family: root.c.font; font.pixelSize: root.c.textSize }
    readonly property real line: metrics.height * lineHeight
    visible: steps.length > 0
    spacing: 4                           // between steps, as between the note's list items

    Text {
        text: "Yours to do"
        // A heading as the note's (NoteView's "Note"), apart from the chips above it and as far from its steps (Jari,
        // #4455): the row's StepsChip still marks steps not ticked in the warning's tint
        topPadding: 14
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
            Row {
                width: parent.width
                spacing: 10
                Text {
                    id: box
                    anchors.top: parent.top; anchors.topMargin: Math.max(0, (root.line - height) / 2)
                    text: Icons.g(step.modelData.done ? "square-check-big" : "square")
                    font.family: Icons.familyLight; font.pixelSize: 17
                    color: step.modelData.done ? root.c.primary : boxHover.hovered ? root.c.title : root.c.dim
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
                text: step.modelData.cmd ? "```\n" + step.modelData.cmd + "\n```" : ""
            }
        }
    }
}
