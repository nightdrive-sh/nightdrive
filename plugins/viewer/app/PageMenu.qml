import QtQuick
import qs.kit

// A right click on a page: Copy while text is selected, and on a link what it leads to (Open Link and Copy Link for a
// web link, as Reader's article menu, #5412; Go to Page for one inside the document). Nothing to offer: no menu.
Item {
    id: root
    required property QtObject c
    signal copy()
    signal follow(var link)
    signal copyLink(string url)

    // At x, y in item; link from the page (PageSlot.linkAt) or null; selected: there is text to copy. The rows' names.
    function openAt(item, x, y, link, selected) {
        const rows = []
        if (link && link.page >= 0)
            rows.push({ act: "follow", text: "Go to Page " + (link.page + 1), glyph: "file-text", link: link })
        else if (link && link.url) {
            rows.push({ act: "follow", text: "Open Link", glyph: "external-link", link: link })
        }
        if (selected) rows.push({ act: "copy", text: "Copy", glyph: "copy", keys: "⌘C" })
        if (link && link.page < 0 && link.url) rows.push({ act: "link", text: "Copy Link", glyph: "link", url: link.url })
        if (!rows.length) return ""
        // The menu shows 24 px right of its anchor (AppMenu.place): a spot that far left puts its corner at the pointer
        spot.parent = item
        spot.x = x - 24; spot.y = y
        menu.hint = link && link.page < 0 ? link.url : ""
        menu.open(spot, rows)
        return rows.map(r => r.text).join(", ")
    }
    function close() { menu.close() }
    readonly property bool shown: menu.shown

    Item { id: spot; width: 1; height: 0 }
    AppMenu {
        id: menu
        c: root.c
        search: false
        menuWidth: 240
        onPicked: item => {
            if (item.act === "copy") root.copy()
            else if (item.act === "link") root.copyLink(item.url)
            else root.follow(item.link)
        }
    }
}
