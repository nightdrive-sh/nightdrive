import QtQuick
import qs
import qs.kit

// A right click on a link in a message (#4058): a small menu at the pointer to open it or copy its address, the kit's
// AppMenu without its search line. A web link: Open Link, Copy URL; an email link: New Message, Copy Email Address (the
// address alone, without mailto: and its subject); anything else only Copy URL, as it doesn't open from a message.
// The address shows under the rows, so it's plain what will be copied.
// Usage: TapHandler { acceptedButtons: Qt.RightButton; onTapped: point => linkMenu.at(textEdit, point.position) }
Item {
    id: root
    required property QtObject c
    required property var app
    property var openLink: null           // Thread.openLink: a picked Open goes the same way as a click

    // Opens on the link under pos in text (a TextEdit); returns false where there is none
    function at(text, pos) {
        const link = text.linkAt(pos.x, pos.y).trim()
        if (!link) return false
        // The menu shows under its anchor, 24 px to its right (AppMenu.place): a spot of no height that far left of
        // the pointer puts its corner at the pointer
        spot.parent = text
        spot.x = pos.x - 24
        spot.y = pos.y
        let shown = link
        try { shown = decodeURIComponent(link) } catch (e) {}
        menu.hint = shown
        menu.open(spot, items(link))
        return true
    }
    function items(link) {
        if (/^https?:\/\//i.test(link))
            return [{ text: "Open Link", glyph: "external-link", act: "open", link: link },
                    { text: "Copy URL", glyph: "copy", act: "copy", value: link }]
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
            else { clip.copy(item.value); root.app.say("Copied") }
        }
    }
}
