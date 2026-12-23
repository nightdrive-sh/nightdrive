import QtQuick
import qs.kit

// A story's menu, on a right click on its card or its row (#5399): Read later and Save, each the other way round once
// the story is there (Remove from Read later, Unsave), and Copy Link, its address on the web (#5412). The kit's AppMenu at the pointer, a short menu of actions with
// no search; the keys a and s do the same.
Item {
    id: root
    required property QtObject c
    required property var app               // the window: toggleLater(), toggleSaved(), hasLink(), copyLink()
    property var story: null

    // item: the card or row clicked; pos: the pointer in it
    function openFor(st, item, pos) {
        story = st
        const rows = [
            { act: "later", text: st.later ? "Remove from Read later" : "Read later", glyph: st.later ? "clock-check" : "clock-plus", keys: "a" },
            { act: "save", text: st.saved ? "Unsave" : "Save", glyph: st.saved ? "bookmark-check" : "bookmark-plus", keys: "s" }
        ]
        if (app.hasLink(st)) rows.push({ act: "link", text: "Copy Link", glyph: "link" })
        menu.openAt(item, pos, rows)
        return rows.map(r => r.text).join(", ")
    }

    AppMenu {
        id: menu
        c: root.c
        search: false
        menuWidth: 280
        onPicked: item => {
            if (!root.story) return
            if (item.act === "later") root.app.toggleLater(root.story)
            else if (item.act === "save") root.app.toggleSaved(root.story)
            else if (item.act === "link") root.app.copyLink(root.story)
        }
    }
}
