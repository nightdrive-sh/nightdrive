import QtQuick
import qs
import "kit/LineHeight.js" as LineHeight

// A line of an article's or a chapter's opening that can be selected with its text (the headline, the standfirst;
// TextSelect.qml, #5411): plain text in a TextEdit, at a line height as Text's lineHeight, cut to maxLines with an
// ellipsis, as Text's elide did. key: its place before the text's blocks (below 0).
TextEdit {
    id: h
    required property QtObject c
    property string full: ""
    property real lineHeight: 1
    property int maxLines: 0                // 0: all of it
    property var sel: null
    property int key: -1
    property Item hit: h
    readonly property bool measure: false
    property string shown: full

    function esc(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }
    text: "<p style=\"margin:0;" + LineHeight.css(lineHeight) + "\">" + esc(shown) + "</p>"
    textFormat: TextEdit.RichText
    wrapMode: TextEdit.Wrap
    readOnly: true
    selectByMouse: false                    // SelectArea.qml does it, on into the text
    activeFocusOnPress: false
    persistentSelection: true
    selectionColor: c.textSel
    selectedTextColor: c.textSelText

    // Too many lines: cut at the last line's end, a word back at a time until the ellipsis fits on it
    onFullChanged: { shown = full; Qt.callLater(fit) }
    onWidthChanged: { shown = full; Qt.callLater(fit) }
    onFontChanged: { shown = full; Qt.callLater(fit) }          // the text size (⌘+ ⌘−)
    function fit() {
        for (let n = 0; n < 12 && maxLines > 0 && lineCount > maxLines; n++) {
            // The middle of the last line kept: its lines are all one height
            const end = positionAt(width - 1, contentHeight * (maxLines - 0.5) / lineCount)
            const cut = shown.slice(0, Math.min(end, shown.length - 1)).replace(/\s*\S*$/, "")
            if (!cut) return
            shown = cut + "…"
        }
    }

    function size() { return length }
    function posAt(x, y) { return positionAt(x, y) }
    function plain(s, e) { return getText(s, e) }
    function show(s, e) { if (e > s) select(s, e); else deselect() }
    Component.onCompleted: { if (sel) sel.add(h); Qt.callLater(fit) }
    Component.onDestruction: if (sel) sel.remove(h)
}
