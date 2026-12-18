import QtQuick
import qs
import qs.kit

// The mouse over an article's or a book's text (#5411): a drag selects (TextSelect.qml), a double click a word, ⇧ and a
// click carries the selection on; a click on a link opens it, anywhere else lets the selection go. A right click on a
// link gives the link's menu (AppLinkMenu, #5398), elsewhere Copy while there is a selection and Copy Link, the
// article's own address on the web (#5412; a book's chapter has none).
// It lies over the text (Pages.qml: over the spread only, so the margins still turn the page). A touch isn't taken:
// a finger's swipe still turns the page or scrolls; the wheel and the touchpad pass through as before.
// pressAt, moveTo, releaseAt and doubleAt are the mouse's steps, in this item's coordinates, so a test can take them
// over IPC (testwin has no mouse: shell.qml's selectDrag and click).
MouseArea {
    id: area
    required property TextSelect sel
    required property QtObject c
    required property var app               // openUrl(), say(), hasLink(), copyLink()
    property var story: null                // the article's, for Copy Link; a book's text has none
    property Flickable flick: null          // a scrolled view, scrolled on by a drag held past its top or bottom

    hoverEnabled: true
    preventStealing: true                   // a drag on the text selects: the pages' ListView mustn't take it to turn
    acceptedButtons: Qt.LeftButton | Qt.RightButton
    cursorShape: hoverLink ? Qt.PointingHandCursor : hoverText ? Qt.IBeamCursor : Qt.ArrowCursor
    property bool hoverText: false
    property string hoverLink: ""

    property var down: null                 // the press's place in the text
    property var anchor: null               // where the selection runs from: the press's place, or ⇧'s selection's
    property point downAt
    property point p                        // shell.qml's test: the place it was asked about
    property bool dragged: false
    property bool worded: false             // a double click picked a word: its release keeps it

    function linkOf(hit) { return hit && hit.inside ? hit.t.linkAt(hit.local.x, hit.local.y) : "" }

    function pressAt(x, y, shift) {
        const hit = sel.at(area, Qt.point(x, y))
        downAt = Qt.point(x, y)
        dragged = false
        worded = false
        down = hit ? { k: hit.k, p: hit.p } : null
        if (!down) return
        anchor = shift && sel.from ? sel.from : { k: hit.k, p: hit.p }
        if (shift && sel.from) { sel.select(anchor, down); dragged = true }
        else down.link = linkOf(hit)
    }
    function moveTo(x, y) {
        if (!down) return
        if (!dragged && Math.abs(x - downAt.x) + Math.abs(y - downAt.y) < 4) return
        dragged = true
        const hit = sel.at(area, Qt.point(x, y))
        if (hit) sel.select(anchor, { k: hit.k, p: hit.p })
    }
    // The link a click opened, else ""
    function releaseAt(x, y) {
        const was = down
        down = null
        if (!was || dragged || worded) return ""
        if (was.link) { app.openUrl(was.link); return was.link }
        sel.deselect()
        return ""
    }
    function doubleAt(x, y) {
        const hit = sel.at(area, Qt.point(x, y))
        if (!hit || !hit.inside) return
        worded = true
        sel.word(hit)
    }
    // A right click: the link's menu, or Copy and Copy Link (each where it has something to copy); the rows' names
    function menuAt(x, y) {
        const hit = sel.at(area, Qt.point(x, y))
        if (linkOf(hit) && linkMenu.at(hit.t, hit.local)) return "link"
        const rows = []
        if (sel.selectedText) rows.push({ act: "copy", text: "Copy", glyph: "copy", keys: "⌘C" })
        if (app.hasLink(story)) rows.push({ act: "link", text: "Copy Link", glyph: "link" })
        if (!rows.length) return ""
        spot.x = x - 24; spot.y = y
        copyMenu.open(spot, rows)
        return rows.map(r => r.text).join(", ")
    }

    onPressed: mouse => {
        // A finger's touch goes on to the view under it: a swipe turns or scrolls
        if (mouse.source !== Qt.MouseEventNotSynthesized) { mouse.accepted = false; return }
        if (mouse.button === Qt.LeftButton) { pressAt(mouse.x, mouse.y, mouse.modifiers & Qt.ShiftModifier); lastAt = mapToItem(flick, mouse.x, mouse.y) }
    }
    onPositionChanged: mouse => {
        if (pressed && (mouse.buttons & Qt.LeftButton)) {
            moveTo(mouse.x, mouse.y)
            if (flick) lastAt = mapToItem(flick, mouse.x, mouse.y)
            return
        }
        const hit = sel.at(area, Qt.point(mouse.x, mouse.y))
        hoverText = !!hit && hit.inside
        hoverLink = linkOf(hit)
    }
    onExited: { hoverText = false; hoverLink = "" }
    onReleased: mouse => { if (mouse.button === Qt.LeftButton) releaseAt(mouse.x, mouse.y) }
    onDoubleClicked: mouse => { if (mouse.button === Qt.LeftButton) doubleAt(mouse.x, mouse.y) }
    onClicked: mouse => { if (mouse.button === Qt.RightButton) menuAt(mouse.x, mouse.y) }

    // A drag held near a scrolled view's top or bottom scrolls it on, faster the further out, and selects on with it
    property point lastAt
    Timer {
        interval: 16; repeat: true
        running: area.flick !== null && area.pressed && area.dragged
        onTriggered: {
            const f = area.flick, y = area.lastAt.y, edge = 36
            const dy = y < edge ? -(edge - y) / 2 : y > f.height - edge ? (y - f.height + edge) / 2 : 0
            if (!dy) return
            const to = Math.max(0, Math.min(Math.max(0, f.contentHeight - f.height), f.contentY + Math.min(40, Math.max(-40, dy))))
            if (to === f.contentY) return
            f.contentY = to
            const p = area.mapFromItem(f, area.lastAt.x, area.lastAt.y)
            area.moveTo(p.x, p.y)
        }
    }

    Item { id: spot; width: 1; height: 0 }
    AppMenu {
        id: copyMenu
        c: area.c
        search: false
        menuWidth: 200
        onPicked: item => { if (item.act === "link") area.app.copyLink(area.story); else area.sel.copy() }
    }
    AppLinkMenu {
        id: linkMenu
        c: area.c
        openLink: link => area.app.openUrl(link)
        onCopied: area.app.say("Copied")
    }
}
