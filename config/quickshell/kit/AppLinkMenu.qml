import QtQuick
import qs

// A right click on a link (Mail's message #4058, Tasks' conversation #4085): a small menu at the pointer to open it or
// copy its address, an AppMenu without its search line. A web link: Open Link, Copy URL; an email link: New Message,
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
            else { clip.copy(item.value); root.copied("") }
        }
    }
}
