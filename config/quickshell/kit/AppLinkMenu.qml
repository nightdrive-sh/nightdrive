import QtQuick
import qs

// A right click on a link (Mail's message #4058, Tasks' conversation #4085): a small menu at the pointer to open it or
// copy its address, an AppMenu without its search line. A web link: Open Link, Copy URL (and Copy Link Text where its
// words aren't the address, #5398); an email link: New Message,
// Copy Email Address (the address alone, without mailto: and its subject); anything else only Copy URL, as an app
// shouldn't open a file: or an app's own link at a stranger's word. The address shows under the rows, so it's plain
// what will be copied. An app's own ref: link (ClaudeReply.refs: a task's #N, a draft's id) has no menu: a right click
// copies its id at once, as a click on Tasks' #N chip copies it (#4148). Copying goes through ClipCopy, so the app links
// ClipCopy.qml into its folder as well.
// One per view; an AppText given it as linkMenu opens it by itself, any other TextEdit with
//   TapHandler { acceptedButtons: Qt.RightButton; onTapped: point => linkMenu.at(textEdit, point.position) }
Item {
    id: root
    required property QtObject c
    property var openLink: link => Qt.openUrlExternally(link)    // a picked Open: the app's own way for a click
    signal copied(string what)                                    // the app says so (its toast); what: a ref's id, else ""

    // Opens on the link under pos in text (a TextEdit); returns false where there is none
    function at(text, pos) {
        const link = text.linkAt(pos.x, pos.y).trim()
        if (!link) return false
        if (link.startsWith("ref:")) {
            let id = link.slice(4)
            try { id = decodeURIComponent(id) } catch (e) {}
            clip.copy(id)
            root.copied(id)
            return true
        }
        // The menu shows under its anchor, 24 px to its right (AppMenu.place): a spot of no height that far left of
        // the pointer puts its corner at the pointer
        spot.parent = text
        spot.x = pos.x - 24
        spot.y = pos.y
        let shown = link
        try { shown = decodeURIComponent(link) } catch (e) {}
        menu.hint = shown
        menu.open(spot, items(link, linkText(text, pos, link)))
        return true
    }
    // The words the link under pos is drawn as (Copy Link Text, #5398): its characters on either side, as far as the
    // same link goes. A TextEdit tells a link only by place, so each character's is asked; "" where it can't be told.
    function linkText(text, pos, link) {
        if (!text.positionAt || !text.positionToRectangle || !text.getText) return ""
        const on = q => {
            if (q < 0 || q >= text.length) return false
            const r = text.positionToRectangle(q)
            return text.linkAt(r.x + 1, r.y + r.height / 2).trim() === link
        }
        let p = text.positionAt(pos.x, pos.y)
        if (!on(p)) p -= 1                  // the place nearest the pointer may be the character's right edge
        if (!on(p)) return ""
        let s = p, e = p
        for (let n = 0; n < 2000 && on(s - 1); n++) s--
        for (let n = 0; n < 2000 && on(e + 1); n++) e++
        return text.getText(s, e + 1).trim()
    }
    // words: the link's text; a row to copy it when it says something else than the address (a [label](url), not
    // "phoronix.com" for https://phoronix.com)
    function items(link, words) {
        if (/^https?:\/\//i.test(link)) {
            const bare = u => u.replace(/^https?:\/\//i, "").replace(/\/$/, "").toLowerCase()
            const rows = [{ text: "Open Link", glyph: "external-link", act: "open", link: link },
                          { text: "Copy URL", glyph: "copy", act: "copy", value: link }]
            if (words && bare(words) !== bare(link))
                rows.push({ text: "Copy Link Text", glyph: "copy", act: "copy", value: words })
            return rows
        }
        const mail = /^mailto:([^?]*)/i.exec(link)
        if (mail) {
            let address = mail[1]
            try { address = decodeURIComponent(address) } catch (e) {}
            return [{ text: "New Message", glyph: "mail-pen", act: "open", link: link },
                    { text: "Copy Email Address", glyph: "copy", act: "copy", value: address }]
        }
        return [{ text: "Copy URL", glyph: "copy", act: "copy", value: link }]
    }

    Item { id: spot; width: 1; height: 0 }
    // Through wl-copy's stdin: a link can carry a token (a sign-in or reset link), which a command line would show
    // to every user in /proc (#1947)
    ClipCopy { id: clip }
    AppMenu {
        id: menu
        c: root.c
        search: false
        menuWidth: 280
        onPicked: item => {
            if (item.act === "open") root.openLink(item.link)
            else { clip.copy(item.value); root.copied("") }
        }
    }
}
