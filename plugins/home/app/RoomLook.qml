import QtQuick
import qs.kit
import "UsualIcons.js" as Usual

// A group's icon and its colour (#5127), from its menu's Icon…: the kit's AppIconPanel, as Tasks' projects have. Both go in
// one edit, so one ⌘Z takes them back. The colour is kept by its name (lib/colours.py), and goes along only when another
// was picked: one this Home doesn't know shows as none, and stays when just the icon changes.
AppIconPanel {
    id: root
    required property QtObject store
    property string room: ""            // its id
    property string had: ""             // the colour it opened with
    plain: "house"
    colors: store.palette
    icons: Usual.NAMES

    function ask(r) {
        room = r.id
        had = store.tintOf(r)
        begin(r.name, r.glyph || plain, had)
    }
    onSaved: {
        const picked = colors.find(p => p.color === color)
        store.edit(["room", "glyph", room, icon].concat(color === had ? [] : [picked ? picked.name : ""]))
        close()
    }
}
