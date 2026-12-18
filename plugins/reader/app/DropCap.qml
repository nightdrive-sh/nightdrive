import QtQuick
import "Flow.js" as Flow

// The drop cap, set as in print (#5436): its capital as high as the text's first capital down to the third line's
// baseline, standing on that baseline, its ink at the column's edge and a steady gap from it to the text. Pages.qml
// keeps one out of sight for the room it takes (room, the width of the space beside it in BlockText); ArticlePage.qml
// draws it beside the BlockText it opens (paragraph), whose first line's baseline places it.
// The heights are the fonts' own capitals (an H's ink), not fixed pixels; a round or slanted letter (O, A, V, W) hangs
// a little past the edge, as its ink at the edge looks set in further than a straight one's.
Text {
    id: cap
    required property QtObject t
    property string letter: ""
    property Item paragraph: null
    readonly property int lines: Flow.CAP_LINES

    // The capitals' heights, measured large: TextMetrics' rectangles are whole pixels, a pixel at 19 px is 7 %
    TextMetrics { id: bodyH; font.family: cap.t.text; font.pixelSize: 1000; text: "H" }
    TextMetrics { id: displayH; font.family: cap.t.display; font.pixelSize: 1000; font.weight: Font.Medium; text: "H" }
    // This letter's ink at the cap's size
    TextMetrics { id: ink; font: cap.font; text: cap.letter }

    readonly property real bodyCap: bodyH.tightBoundingRect.height * t.body / 1000
    readonly property int size: displayH.tightBoundingRect.height > 0
        ? Math.round(((lines - 1) * t.bodyLine + bodyCap) / displayH.tightBoundingRect.height * 1000) : t.bodyLine * lines
    // How far its ink hangs left of the edge: slanted sides more than round ones; an accent doesn't change it
    readonly property string bare: letter.normalize("NFD").charAt(0)
    readonly property real hang: !letter ? 0 : /[AVWYJ]/.test(bare) ? Math.round(size * 0.05)
                                           : /[OQCG]/.test(bare) ? Math.round(size * 0.025) : 0
    readonly property int gap: Math.round(t.body * 0.45)
    readonly property real room: letter ? Math.ceil(ink.tightBoundingRect.width - hang + gap) : 0

    x: -ink.tightBoundingRect.x - hang
    y: paragraph ? paragraph.y + paragraph.firstBaseline + (lines - 1) * paragraph.lineH - baselineOffset : 0
    text: letter
    font.family: t.display; font.pixelSize: size; font.weight: Font.Medium
}
