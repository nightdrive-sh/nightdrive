import QtQuick
import qs

// A button: a glyph and a label in a soft pill, for what the view on show can do (Play, Queue, New task). Tasks'
// (#3885), in three levels: strong, filled with the theme colour, is the one the view leads to (Do task, Record);
// plain has a raised ground and a thin edge; quiet has no ground until the pointer is on it (Back, Cancel). tinted is a
// soft ground of the theme colour, for choices on a coloured card (Tasks' question from Claude). large is a page's size
// (36 px, Tasks); else 28, a toolbar's, so a header keeps its height. on lights the glyph for a state that holds
// (playing, on the shelf); busy turns it (a spinner glyph: Sending…). glyphRotation turns it by a clock of the app's own
// (Tasks' Spin, 20 frames a second: Do task's starting mark, #4004) instead of an animation at the display's rate.
// busySignal: while busy the feed glyph's parts light in turn instead (SignalGlyph: Reader's Add, #5451), as an rss
// glyph turning reads as a spinner.
//
// The tip tells what it does and its key, below it and ending at its right edge, as such buttons sit at the window's right
// (tipAlign "left" for one at its left: it starts at its left edge, so a clipping page doesn't cut it). Under the pointer
// it rises over its neighbours, which would otherwise draw over its tip. Without a label (a narrow window) it is the
// glyph alone, and the tip says the rest.
// cap shows its key in the pill as the kit's KeyCap, after the label ("▷ Start [S]"), the button otherwise as it was:
// for a button that is the view's one way on, where the key is worth seeing without the pointer (Tasks' PM Start, #4039).
// maxWidth caps it: past it the label ends in an ellipsis, so a button with a long label (Tasks' back to a project, #4438)
// gives way to its neighbours instead of lying under them. Unset, it is as wide as its label. compact shows the glyph
// alone, its label left to the tip; fullWidth is its width with the label all the same, so a bar can tell whether its
// buttons' labels fit and make them compact without the measure looping back (Tasks' page bar, #4438).
// opens puts a small chevron after the label: a click opens a menu under the button (Maps' Add stop, #6075).
// A large one that is its glyph alone is as wide as high, its glyph 18 as AppHeaderButton's: at the 15 it has beside a
// label it read small in its round ground (#5682).
Rectangle {
    id: root
    required property QtObject c
    property string glyph: ""
    property string label
    property bool large: false
    property bool strong: false
    property bool quiet: false
    property bool tinted: false
    property bool on: false
    property bool busy: false
    property bool busySignal: false
    property color hoverColor: c.hover      // under the pointer; a coloured card gives its own, which shows on it
    readonly property bool pill: true      // AppPageHeader tells its pills from its bare glyphs by it
    readonly property int wordGlyph: large ? 15 : 13        // the glyph beside a label
    property int glyphSize: large && !labelShown ? 18 : wordGlyph
    property color glyphColor: c.text      // at rest and under the pointer; strong and on have their own
    property string glyphFamily: Icons.familyLight
    property real glyphRotation: 0
    property string tip: ""
    property string keys: ""
    property string cap: ""                // a key shown as a cap in the pill ("s"); "": none
    property string tipAlign: "right"      // the tip's edge that lines up with the button's: "right" or "left"
    property real maxWidth: Infinity
    property bool compact: false
    // true: a panel's answer (Print, Cancel), which AppPanel keeps in sight under its scrolling column, as it does
    // AppPanelButton's: a panel in today's style (Files' Print, #4927) answers with these, their keys as caps
    property bool panelAnswer: false
    property bool opens: false
    readonly property bool labelShown: label !== "" && !compact
    // From wordGlyph (Lucide's glyphs are as wide as their size), not the glyph drawn, which compact changes
    readonly property real fullWidth: large && label === "" && cap === "" ? implicitHeight : (glyph !== "" ? wordGlyph : 0)
        + (label !== "" ? labelText.implicitWidth + (glyph !== "" ? row.spacing : 0) + (large ? 30 : 24) : (large ? 18 : 14))
        + (cap !== "" ? capKey.implicitWidth + row.spacing : 0) + (opens ? opener.implicitWidth + row.spacing : 0)
    readonly property alias hovered: hover.hovered
    signal clicked()
    readonly property real pad: labelShown ? (large ? 30 : 24) : (large ? 18 : 14)
    // From maxWidth, not width, so the label's width doesn't loop back through implicitWidth
    readonly property real labelRoom: maxWidth - pad - (glyph !== "" ? glyphText.implicitWidth + row.spacing : 0)
                                      - (cap !== "" ? capKey.implicitWidth + row.spacing : 0) - (opens ? opener.implicitWidth + row.spacing : 0)
    implicitWidth: large && !labelShown && cap === "" ? implicitHeight : Math.min(maxWidth, row.implicitWidth + pad)
    implicitHeight: large ? 36 : 28
    radius: height / 2
    z: hovered ? 1 : 0
    color: strong ? (hovered ? Qt.lighter(c.primary, 1.12) : c.primary)
         : tinted ? Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hovered ? 0.34 : 0.2)
         // Quiet at rest is the hover colour with no alpha, not "transparent" (black): the fade to hover went through a
         // dark grey, a flash under the pointer (Jari, #3885)
         : hovered ? hoverColor : quiet ? Qt.rgba(hoverColor.r, hoverColor.g, hoverColor.b, 0) : c.raised
    border.width: strong || quiet || tinted ? 0 : 1
    border.color: c.divider
    opacity: enabled ? 1 : 0.45
    Behavior on color { ColorAnimation { duration: 120 } }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: if (root.enabled) root.clicked() }
    Row {
        id: row
        anchors.centerIn: parent
        spacing: root.large ? 8 : 7
        Text {
            id: glyphText
            textFormat: Text.PlainText
            visible: root.glyph !== ""
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(root.glyph); font.family: root.glyphFamily; font.pixelSize: root.glyphSize
            readonly property color tint: root.strong ? root.c.solid : root.on ? root.c.primary : root.glyphColor
            // Clear, not hidden, while the signal shows in its place: it keeps the pill's width, and opacity would hide
            // the signal too, its child
            color: root.busy && root.busySignal ? "transparent" : tint
            // A transform, not rotation: busy's animation below owns that property
            transform: Rotation { origin.x: glyphText.width / 2; origin.y: glyphText.height / 2; angle: root.glyphRotation }
            // Turns while busy, and stands straight again after: a stopped animation leaves its angle where it was
            RotationAnimation on rotation {
                running: root.busy && !root.busySignal; from: 0; to: 360; duration: 1100; loops: Animation.Infinite
                onRunningChanged: if (!running) glyphText.rotation = 0
            }
            SignalGlyph {
                visible: root.busy && root.busySignal
                running: visible
                anchors.centerIn: parent
                size: root.glyphSize
                tint: glyphText.tint
            }
        }
        Text {
            id: labelText
            visible: root.labelShown
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(0, Math.min(implicitWidth, root.labelRoom))
            elide: Text.ElideRight
            // A label can be data (an Inbox sender's button): with a tag in it Qt would read it as HTML and load an <img>
            textFormat: Text.PlainText
            text: root.label; font.family: root.c.font; font.pixelSize: root.large ? Theme.size.text : Theme.size.small
            font.weight: root.strong ? Theme.weight.demibold : Theme.weight.medium
            color: root.strong ? root.c.solid : root.c.text
        }
        Text {
            id: opener
            visible: root.opens
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: Icons.g("chevron-down"); font.family: Icons.familyLight; font.pixelSize: root.wordGlyph - 1
            color: root.strong ? root.c.solid : root.c.dim
        }
        // In the label's colour, so it reads on strong's fill as on plain's ground; smaller than a hint's, to fit the pill
        KeyCap {
            id: capKey
            visible: root.cap !== ""
            anchors.verticalCenter: parent.verticalCenter
            c: root.c; keys: root.cap
            tint: root.strong ? root.c.solid : root.c.text
            ground: root.strong ? Qt.rgba(root.c.solid.r, root.c.solid.g, root.c.solid.b, 0.16) : undefined
            capSize: root.large ? 19 : 18      // a large pill's cap stays small beside its label (Jari, #4039)
        }
    }
    Tip { x: root.tipAlign === "left" ? 0 : parent.width - width; y: parent.height + 8; c: root.c; text: root.tip; keys: root.keys; hovered: root.hovered }
}
