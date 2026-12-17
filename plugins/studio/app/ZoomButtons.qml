import QtQuick
import qs
import qs.kit

// The roll's − and + (#5314), with the 4 bars' fit between them (#5380): two small round buttons floating over the grid's bottom-right corner, the same zoom as
// Ctrl scroll and the + − keys (PianoRoll's zoomBy, which keeps the playhead or the view's centre in place). A button
// at the zoom's limit is dimmed and does nothing.
// Each takes the press itself with a MouseArea, every button: a TapHandler only grabs passively, and the pen's
// MouseArea under it would draw (or erase) a note on the same click.
Row {
    id: zoomButtons
    required property QtObject c
    required property var roll
    spacing: 6
    signal wheel(var w, var from)

    Repeater {
        // The middle one (#5380, dir 0): 4 whole bars fill the view, from the playhead's bar (roll.fitBars)
        model: [
            { dir: -1, glyph: "minus", tip: "Zoom out", keys: "−", name: "out" },
            { dir: 0, glyph: "move-horizontal", tip: "Fit 4 bars", keys: "0", name: "fit" },
            { dir: 1, glyph: "plus", tip: "Zoom in", keys: "+", name: "in" }
        ]
        delegate: Rectangle {
            id: ball
            required property var modelData
            objectName: "zoom:" + modelData.name
            readonly property bool can: modelData.dir === 0 ? true
                                      : modelData.dir > 0 ? zoomButtons.roll.zoom < zoomButtons.roll.maxZoom - 1e-6
                                                          : zoomButtons.roll.zoom > zoomButtons.roll.minZoom + 1e-6
            readonly property bool hovered: area.containsMouse && can
            // A step up from the grid, with the line's edge, as the kit's round ↓ (ClaudeToEnd) is from its pane: the
            // window's own colour would vanish into the grid's
            width: 28; height: 28; radius: 14
            color: hovered ? Qt.lighter(zoomButtons.c.raised, 1.25) : zoomButtons.c.raised
            border.width: 1
            border.color: zoomButtons.c.line
            opacity: can ? (hovered ? 1 : 0.94) : 0.5
            function press() {
                if (modelData.dir === 0) zoomButtons.roll.fitBars()
                else if (can) zoomButtons.roll.zoomBy(modelData.dir)
            }

            Text {
                anchors.centerIn: parent
                textFormat: Text.PlainText
                text: Icons.g(ball.modelData.glyph)
                font.family: Icons.familyMedium; font.pixelSize: 14
                color: ball.hovered ? zoomButtons.c.title : ball.can ? zoomButtons.c.text : zoomButtons.c.dim
            }
            MouseArea {
                id: area
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                cursorShape: ball.can ? Qt.PointingHandCursor : Qt.ArrowCursor
                onClicked: m => { if (m.button === Qt.LeftButton) ball.press() }
                // Handled, so the double click is taken here: an unhandled one goes on to the pen under the button,
                // whose double click erases a note (review). It also takes the second click's step.
                onDoubleClicked: m => { if (m.button === Qt.LeftButton) ball.press() }
                // Held over a button, the wheel still zooms and scrolls the grid as anywhere else in it
                onWheel: w => zoomButtons.wheel(w, area)
            }
            Tip {
                x: parent.width - width; y: -height - 8
                c: zoomButtons.c; text: ball.modelData.tip; keys: ball.modelData.keys; hovered: area.containsMouse
            }
        }
    }
}
