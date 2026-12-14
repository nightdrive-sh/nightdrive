import QtQuick
import qs.kit
import "UsualIcons.js" as Usual

// A group's icon and its colour (#5127), from its menu's Icon…: the kit's AppIconPanel, as Tasks' projects have. Both go in
// one edit, so one ⌘Z takes them back, and each only when another was picked: what changed meanwhile (Claude, a sync) stays,
// and so does a colour this Home doesn't know, which shows as none. The colour is kept by its name (lib/colours.py).
AppIconPanel {
    id: root
    required property QtObject store
    property string room: ""            // its id
    property string had: ""             // the colour it opened with
    property string hadIcon: ""
    plain: "house"
    colors: store.palette
    icons: Usual.NAMES

    function ask(r) {
        room = r.id
        had = store.tintOf(r)
        hadIcon = r.glyph || plain
        begin(r.name, hadIcon, had)
    }
    onSaved: {
        const picked = colors.find(p => p.color === color), name = picked ? picked.name : ""
        if (icon !== hadIcon) store.edit(["room", "glyph", room, icon].concat(color === had ? [] : [name]))
        else if (color !== had) store.edit(["room", "colour", room, name])
        close()
    }
}
