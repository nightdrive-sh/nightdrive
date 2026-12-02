import QtQuick

// A read-only text that can be selected with the mouse and copied (⌘C through AppSelection), in place of a Text:
//   AppText { c: win.look; content: md; rich: true; lineHeight: 1.3; onLinkActivated: link => … }
// A TextEdit, as Text has no selection. It never takes the keyboard (activeFocusOnPress off): a click must not take the
// keys from the window or its field; persistentSelection keeps the selection drawn without the focus. A drag on the text
// selects (Qt keeps a mouse drag in a TextEdit from flicking its view); the wheel and the touchpad still scroll.
// TextEdit has no lineHeight, so the text is always given as rich text with the CSS line-height Qt does read on <p>, <li>
// and <td> (task boxes are a table): plain text is escaped into one paragraph that keeps its spaces and new lines.
// links: true makes the web addresses in plain text links too (rich text has its own, from Markdown.js); refs an app's
// own names (ClaudeReply.refs).
// A click on a link always reaches onLinkActivated: TextEdit's own activation misses many clicks (below).
// linkMenu (the view's AppLinkMenu): a right click on a link opens it, Open Link and Copy URL (#4085); elsewhere a
// right click does nothing, as before, and the selection stays.
// linkTip (a function of a link, its words or ""): a link the pointer rests on gets the kit's Tip under it, as a button
// does (Tasks: a task's #N its title, #4170).
TextEdit {
    id: t
    required property var c
    property string content: ""
    property bool rich: false             // content is HTML (Markdown.js), else plain text
    property real lineHeight: 1           // proportional, as Text's
    property bool links: false            // plain text: its http(s) addresses become links
    property var linkMenu: null           // an AppLinkMenu for a right click on a link
    property var refs: null               // plain text: a RegExp of an app's own names, made ref: links (ClaudeReply)
    property var linkTip: null            // link => the words of its tip, "" for none

    readonly property string css: lineHeight !== 1 ? "line-height:" + Math.round(lineHeight * 100) + "%;" : ""
    function escaped(s) {
        return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/\r\n?/g, "\n")
    }
    // Plain text with its addresses as links (links), and what refs matches as ref: links (ClaudeReply.refs: a task's
    // #N in Tasks' thread, #4148), each part escaped. The end of an address leaves out the punctuation that closes a
    // sentence or a bracket, as Markdown.js does.
    function linked(s) {
        const look = "color:" + (c.primary !== undefined ? c.primary : color) + "; text-decoration:none"
        const a = (href, text) => "<a href=\"" + href + "\" style=\"" + look + "\">" + text + "</a>"
        const own = part => refs ? escaped(part).replace(refs, (all, id) => a("ref:" + encodeURIComponent(id), all))
                                 : escaped(part)
        if (!links) return own(s)
        return s.split(/(https?:\/\/[^\s<>"]*[^\s<>".,;:!?)\]'])/i).map((part, i) =>
            i % 2 ? a(escaped(part).replace(/"/g, "&quot;"), escaped(part)) : own(part)).join("")
    }
    function styled(html) {
        if (!css) return html
        // Into each paragraph's and item's own style, or a style of its own
        return html.replace(/<(p|li|td)(\s+style\s*=\s*")/gi, (m, tag, rest) => "<" + tag + rest + css)
                   .replace(/<(p|li|td)(?=[\s>])(?![^>]*\bstyle\s*=)/gi, (m, tag) => "<" + tag + " style=\"" + css + "\"")
    }

    text: rich ? styled(content) : "<p style=\"white-space:pre-wrap;" + css + "\">" + (links || refs ? linked(content) : escaped(content)).replace(/\n/g, "<br>") + "</p>"
    textFormat: TextEdit.RichText
    wrapMode: TextEdit.Wrap
    readOnly: true
    selectByMouse: true
    activeFocusOnPress: false
    persistentSelection: true
    font.family: c.font
    color: c.body
    selectionColor: c.textSel
    selectedTextColor: c.textSelText
    onSelectedTextChanged: AppSelection.took(t)
    Component.onDestruction: if (AppSelection.current === t) AppSelection.current = null
    HoverHandler { id: hover; cursorShape: t.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }

    // The tip of the link under the pointer, under its first letter: the line's rectangles found from the pointer back
    // to where the link starts (a link may break at the line's end: then where it starts on this line). Placed a moment
    // later: TextEdit's hoveredLink changes before the HoverHandler has the pointer's new place
    onHoveredLinkChanged: if (linkTip && tip.item) Qt.callLater(placeTip)
    function placeTip() {
        const link = hoveredLink
        const words = link ? linkTip(link) || "" : ""
        tip.item.text = words
        if (!words) return
        const p = hover.point.position
        let i = positionAt(p.x, p.y)
        let r = positionToRectangle(i)
        for (let k = 0; k < 64 && i > 0; k++) {
            const before = positionToRectangle(i - 1)
            if (before.y !== r.y || linkAt(before.x + 1, before.y + before.height / 2) !== link) break
            i--; r = before
        }
        tip.item.x = r.x
        tip.item.y = r.y + r.height + 6
        if (tip.item.shown) tip.item.place()
    }
    Loader {
        id: tip
        active: t.linkTip !== null
        sourceComponent: Tip { c: t.c; maxWidth: 420; hovered: t.hoveredLink !== "" }
    }

    // TextEdit activates a link only when the release finds no selection, and with selectByMouse the press itself
    // often leaves one: at scale 2 a click on a half pixel missed 3 of 10 times with no movement at all, and a pointer
    // that moves a pixel or two during the click (a touchpad's) missed more (#3984). A tap (a drag stays a selection)
    // on a link sends it here when TextEdit didn't; passive, so the press still selects and places the cursor.
    property bool linkSent: false
    onLinkActivated: linkSent = true
    TapHandler {
        onPressedChanged: if (pressed) t.linkSent = false
        onTapped: point => {
            const link = t.linkAt(point.position.x, point.position.y)
            if (!link) return
            // TextEdit's own release comes after the handlers': see whether it sent the link first
            Qt.callLater(() => {
                if (t.linkSent) return
                t.deselect()
                t.linkActivated(link)
            })
        }
    }
    TapHandler {
        enabled: t.linkMenu !== null
        acceptedButtons: Qt.RightButton
        onTapped: point => t.linkMenu.at(t, point.position)
    }
}
