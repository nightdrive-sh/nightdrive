import QtQuick
import qs.kit

// A project's icon and colour (#3882), from its menu: the kit's AppIconPanel, its keys and looks. Save keeps both by
// `tasks list-look` (lib/look.py: files in the list's folder, so the Hub syncs them), with its Undo in the toast and ⌘Z.
AppIconPanel {
    id: root
    required property var app           // the window: load(), keepList(), keysBack()
    required property var cli
    required property var toast
    required property var undos
    property var list: null             // the sidebar's source: { id, name, glyph, tint }

    function open(l) {
        if (!l || l.kind !== "list") return
        list = l
        begin(l.name, l.glyph === "folder" ? "" : l.glyph, l.tint || "")
    }
    onSaved: {
        busy = true
        cli.run(["list-look", "--json", "--icon", icon === "folder" ? "" : icon, "--color", color, "--", list.id], (d, err) => {
            busy = false
            if (!d) { toast.show(err, { danger: true }); return }
            close()
            app.keepList(d.id)
            app.load()
            undos.push({ sid: d.undo, id: "", list: d.id }, d.name + "'s look changed")
        })
    }
    onClosed: app.keysBack()
    // The palette is the command's, read once, so the window and `tasks list-look` offer the same
    Component.onCompleted: cli.run(["list-look", "--palette", "--json"], d => { if (d) { colors = d.colors; icons = d.icons } })
}
