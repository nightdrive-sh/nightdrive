import QtQuick

// A headline over several lines, each exactly `ratio` × the type's size under the one before (#6109). Text's own
// lineHeight multiplies the line's natural height, and a sign the headline's font lacks (↦, an emoji, CJK) comes from
// another font whose taller lines Qt gives to every line it shaped with it: 1.18 became 1.49. So the lines are found
// with a TextEdit nobody sees, which tells where it breaks them, and each is a Text of its own, placed by its baseline.
// The type is the biggest from size down to minSize whose lines fit in room; past that the last line ends in an ellipsis.
Item {
    id: h
    property string text: ""
    property string family: ""
    property int weight: Font.Medium
    property int size: 20
    property int minSize: size
    property real ratio: 1.12
    property real room: 0                   // the height it may take
    // Its own side unless told: the right for Hebrew or Arabic, one for all its lines, by the whole headline's direction
    property int align: probe.effectiveHorizontalAlignment
    property color color: "white"

    property int fitted: size               // the size it got
    readonly property int pitch: pitchOf(fitted)
    property var lines: []
    readonly property real contentHeight: lines.length * pitch
    implicitHeight: contentHeight

    function pitchOf(px) { return Math.round(px * ratio) }
    function linesIn(px) { return Math.max(1, Math.floor(room / pitchOf(px))) }
    function fits(px) {
        probe.font.pixelSize = px
        return probe.lineCount <= linesIn(px) && probe.contentWidth <= width + 0.5
    }

    // A lay asked for later can come once the row is on its way out: Qt 6.12 still calls it then, with the functions here
    // gone ("fits is not a function")
    property bool gone: false
    Component.onDestruction: gone = true

    function lay() {
        if (gone || width <= 0 || room <= 0 || !text) { lines = []; return }
        probe.wrapMode = TextEdit.WordWrap              // a word too long for the line asks for smaller type first
        probe.width = width
        probe.text = text.replace(/\s+/g, " ").trim()   // a feed's line breaks are not the headline's
        let px = size
        if (!fits(size)) {
            let lo = Math.min(minSize, size), hi = size // hi doesn't fit; lo is taken whether it does or not
            while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (fits(mid)) lo = mid; else hi = mid }
            px = lo
        }
        probe.font.pixelSize = px
        probe.wrapMode = TextEdit.Wrap                  // and is broken only when the smallest is too big as well
        const all = probe.text, most = linesIn(px), out = []
        for (let from = 0; from < all.length;) {
            const end = out.length === most - 1 ? all.length : lineEnd(from, all.length)
            out.push(all.slice(from, end).trim())
            from = end
        }
        fitted = px
        lines = out
    }
    // Where the line that starts at from ends: the first place whose cursor stands on a lower line
    function lineEnd(from, length) {
        const y = probe.positionToRectangle(from).y
        let lo = from, hi = length
        if (probe.positionToRectangle(length).y <= y) return length
        while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (probe.positionToRectangle(mid).y > y) hi = mid; else lo = mid }
        return hi
    }

    onTextChanged: Qt.callLater(lay)
    onWidthChanged: Qt.callLater(lay)
    onRoomChanged: Qt.callLater(lay)
    onSizeChanged: Qt.callLater(lay)
    onMinSizeChanged: Qt.callLater(lay)
    onRatioChanged: Qt.callLater(lay)
    onFamilyChanged: Qt.callLater(lay)
    onWeightChanged: Qt.callLater(lay)
    Component.onCompleted: lay()

    TextEdit {
        id: probe
        visible: false
        textFormat: TextEdit.PlainText
        font.family: h.family; font.weight: h.weight
    }
    FontMetrics { id: metrics; font.family: h.family; font.weight: h.weight; font.pixelSize: h.fitted }
    Repeater {
        model: h.lines
        Text {
            required property int index
            required property string modelData
            // Its baseline where the headline's font alone would have it, whatever other font the line needs
            y: index * h.pitch + metrics.ascent - baselineOffset
            width: h.width
            textFormat: Text.PlainText
            elide: index === h.lines.length - 1 ? Text.ElideRight : Text.ElideNone
            horizontalAlignment: h.align
            text: modelData
            font.family: h.family; font.weight: h.weight; font.pixelSize: h.fitted
            color: h.color
        }
    }
}
