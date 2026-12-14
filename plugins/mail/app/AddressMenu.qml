import QtQuick
import qs
import qs.kit

// A right click on an address in a message's header (#4412): the sender's name or address, or a To, Cc or Bcc line
// (Recipients.qml). One person: Copy Email Address, Copy Name and Address (when the header gives a name), New Message to
// them, and with Nightdrive Contacts Open in Contacts or Add to Contacts, as the button beside the address. A closed To
// line of several people: Copy Email Addresses, Copy Names and Addresses, and New Message to all of them but you. The
// addresses show under the rows, so it's plain what will be copied, as in the link menu (AppLinkMenu). New Message
// starts from the account shown, with its signature, as n does (Writing.compose). One per Thread, in its window:
// AppMenu draws in the window it is in.
Item {
    id: root
    required property var app             // shell.qml's window: compose, say, book, accounts
    required property QtObject c

    readonly property bool shown: menu.shown

    // item: what was clicked; pos: the click in its coordinates; people: [{ name, address }] (addresses.js), those
    // without an address (an empty group) left out
    function show(item, pos, people) {
        const ps = people.filter(p => p.address.indexOf("@") > 0)
        if (!ps.length) return
        spot.parent = item
        spot.x = pos.x - 24                  // AppMenu shows 24 px right of its anchor: the corner at the pointer
        spot.y = pos.y
        menu.hint = ps.map(p => p.address).join(", ")
        menu.open(spot, ps.length === 1 ? one(ps[0]) : many(ps))
    }
    // The name a header gave, or Contacts' for a bare address; "" when there is none to add
    function nameOf(p) {
        if (p.name && p.name !== p.address) return p.name
        return app.book.known(p.address) ? app.book.names[p.address.toLowerCase()] : ""
    }
    function one(p) {
        const name = nameOf(p), full = app.book.nameAddr(name, p.address)
        // New Message first, as the kit's menu on a mailto: link has it (AppLinkMenu, #5139)
        const rows = [{ text: "New Message", glyph: "mail-pen", run: () => write(full) },
                      { text: "Copy Email Address", glyph: "copy", run: () => copy(p.address, "Email address copied") }]
        if (name) rows.push({ text: "Copy Name and Address", glyph: "copy", run: () => copy(full, "Name and address copied") })
        if (app.book.available)
            rows.push(app.book.known(p.address)
                ? { text: "Open in Contacts", glyph: "contact", run: () => app.book.show(p.address) }
                : { text: "Add to Contacts", glyph: "user-plus", run: () => app.book.add(name, p.address) })
        return rows
    }
    function many(ps) {
        const full = ps.map(p => app.book.nameAddr(nameOf(p), p.address)).join(", ")
        // Not to yourself, as Reply leaves your own accounts out: a To line of you and others writes to the others
        const mine = app.accounts.map(a => (a.address || "").toLowerCase())
        const others = ps.filter(p => mine.indexOf(p.address.toLowerCase()) < 0)
        const to = (others.length ? others : ps).map(p => app.book.nameAddr(nameOf(p), p.address)).join(", ")
        return [
            { text: "New Message to All", glyph: "mail-pen", run: () => write(to) },
            { text: "Copy Email Addresses", glyph: "copy",
              run: () => copy(ps.map(p => p.address).join(", "), ps.length + " email addresses copied") },
            { text: "Copy Names and Addresses", glyph: "copy", run: () => copy(full, ps.length + " addresses copied") }
        ]
    }
    function copy(text, said) { clip.copy(text); app.say(said) }
    function write(to) { app.compose("new", null, { to: to }) }

    Item { id: spot; width: 1; height: 0 }
    ClipCopy { id: clip }
    AppMenu {
        id: menu
        c: root.c
        search: false
        menuWidth: 260
        onPicked: item => item.run()
    }
}
