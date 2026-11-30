import QtQuick

// A read-only text that can be selected with the mouse and copied (⌘C through AppSelection), in place of a Text:
//   AppText { c: win.look; content: md; rich: true; lineHeight: 1.3; onLinkActivated: link => … }
// A TextEdit, as Text has no selection. It never takes the keyboard (activeFocusOnPress off): a click must not take the
// keys from the window or its field; persistentSelection keeps the selection drawn without the focus. A drag on the text
// selects (Qt keeps a mouse drag in a TextEdit from flicking its view); the wheel and the touchpad still scroll.
// TextEdit has no lineHeight, so the text is always given as rich text with the CSS line-height Qt does read on <p>, <li>
// and <td> (task boxes are a table): plain text is escaped into one paragraph that keeps its spaces and new lines.
TextEdit {
    id: t
    required property var c
    property string content: ""
    property bool rich: false             // content is HTML (Markdown.js), else plain text
    property real lineHeight: 1           // proportional, as Text's

    readonly property string css: lineHeight !== 1 ? "line-height:" + Math.round(lineHeight * 100) + "%;" : ""
    function escaped(s) {
        return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/\r\n?/g, "\n")
    }
    function styled(html) {
        if (!css) return html
        // Into each paragraph's and item's own style, or a style of its own
        return html.replace(/<(p|li|td)(\s+style\s*=\s*")/gi, (m, tag, rest) => "<" + tag + rest + css)
                   .replace(/<(p|li|td)(?=[\s>])(?![^>]*\bstyle\s*=)/gi, (m, tag) => "<" + tag + " style=\"" + css + "\"")
    }

    text: rich ? styled(content) : "<p style=\"white-space:pre-wrap;" + css + "\">" + escaped(content).replace(/\n/g, "<br>") + "</p>"
    textFormat: TextEdit.RichText
    wrapMode: TextEdit.Wrap
    readOnly: true
    selectByMouse: true
    activeFocusOnPress: false
    persistentSelection: true
    font.family: c.font
    color: c.body
    selectionColor: c.sel
    selectedTextColor: color
    onSelectedTextChanged: AppSelection.took(t)
    Component.onDestruction: if (AppSelection.current === t) AppSelection.current = null
    HoverHandler { cursorShape: t.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
}
