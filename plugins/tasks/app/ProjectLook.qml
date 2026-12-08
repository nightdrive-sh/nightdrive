import QtQuick
import qs
import qs.kit

// A project's icon and colour (#3882), from its menu: the theme's colours as swatches, then icons in a grid, and how
// the project will look over them. A click picks, Save keeps both by `tasks list-look` (lib/look.py: files in the
// list's folder, so the Hub syncs them), with its Undo in the toast and ⌘Z. Keys: Tab between the colours and the
// icons, the arrows (h j k l) in them, ⏎ saves, Esc leaves it as it was.
AppPanel {
    id: root
    required property var app           // the window: load(), keepList(), keysBack()
    required property var cli
    required property var toast
    required property var undos
    property var list: null             // the sidebar's source: { id, name, glyph, tint }
    property var colors: []             // [{ name, color }], `tasks list-look --palette`
    property var icons: []
    property string icon: ""
    property string color: ""
    property bool inIcons: false        // where the keys are: the colours' row or the icons' grid
    property int colorAt: 0
    property int iconAt: 0
    property bool busy: false
    visible: false
    cardWidth: Math.min(560, width - 24)
    spacing: 16

    // The swatches: none first (the plain folder in the text's colour), then the palette's
    readonly property var swatches: [{ name: "None", color: "" }].concat(colors)

    function open(l) {
        if (!l || l.kind !== "list") return
        list = l
        icon = l.glyph === "folder" ? "" : l.glyph
        color = l.tint || ""
        colorAt = Math.max(0, swatches.findIndex(s => s.color === color))
        iconAt = Math.max(0, icons.indexOf(icon || "folder"))
        inIcons = false
        visible = true
        forceActiveFocus()
    }
    function close() { if (!busy) { visible = false; app.keysBack() } }
    function save() {
        if (busy || !list) return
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
    // The palette is the command's, read once, so the window and `tasks list-look` offer the same
    Component.onCompleted: cli.run(["list-look", "--palette", "--json"], d => { if (d) { colors = d.colors; icons = d.icons } })

    onOutsideTapped: close()
    Keys.onPressed: e => {
        const k = e.key
        if (k === Qt.Key_Escape) close()
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) { if (!e.isAutoRepeat) save() }     // not the ⏎ still held from the menu (#4599)
        else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) inIcons = !inIcons
        else if (!inIcons) {
            if (k === Qt.Key_Left || k === Qt.Key_H) colorAt = Math.max(0, colorAt - 1)
            else if (k === Qt.Key_Right || k === Qt.Key_L) colorAt = Math.min(swatches.length - 1, colorAt + 1)
            else if (k === Qt.Key_Down || k === Qt.Key_J) { inIcons = true; e.accepted = true; return }
            color = swatches[colorAt].color
        } else {
            const n = icons.length, per = iconGrid.perRow
            if (k === Qt.Key_Left || k === Qt.Key_H) iconAt = Math.max(0, iconAt - 1)
            else if (k === Qt.Key_Right || k === Qt.Key_L) iconAt = Math.min(n - 1, iconAt + 1)
            else if (k === Qt.Key_Up || k === Qt.Key_K) { if (iconAt < per) inIcons = false; else iconAt -= per }
            else if (k === Qt.Key_Down || k === Qt.Key_J) iconAt = Math.min(n - 1, iconAt + per)
            if (inIcons) icon = icons[iconAt]
        }
        e.accepted = true
    }

    // How it will look: the sidebar's row at a larger size
    Row {
        spacing: 12
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(root.icon || "folder")
            font.family: Icons.familyLight; font.pixelSize: 26
            color: root.color || root.c.dim
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: root.list ? root.list.name : ""
            font.family: root.c.font; font.pixelSize: Theme.size.display; font.weight: Theme.weight.demibold
            color: root.c.title
        }
    }
    Text {
        text: "COLOUR"
        font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.demibold; font.letterSpacing: 1.1
        color: root.c.faint
    }
    Flow {
        width: parent.width
        spacing: 8
        Repeater {
            model: root.swatches
            delegate: Item {
                id: sw
                required property var modelData
                required property int index
                width: 34; height: 34
                Rectangle {
                    anchors.fill: parent; radius: width / 2
                    color: "transparent"; border.width: 2
                    border.color: !root.inIcons && sw.index === root.colorAt ? root.c.primary
                                : swHover.hovered ? root.c.line : "transparent"
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: 24; height: 24; radius: 12
                    color: sw.modelData.color || "transparent"
                    border.width: sw.modelData.color ? 0 : 1.5
                    border.color: root.c.dim
                }
                Text {
                    visible: sw.modelData.color === root.color
                    anchors.centerIn: parent
                    text: Icons.g("check"); font.family: Icons.family; font.pixelSize: 14
                    color: sw.modelData.color ? root.c.solid : root.c.dim
                }
                HoverHandler { id: swHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: { root.inIcons = false; root.colorAt = sw.index; root.color = sw.modelData.color } }
            }
        }
    }
    Text {
        text: "ICON"
        font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.demibold; font.letterSpacing: 1.1
        color: root.c.faint
    }
    Flow {
        id: iconGrid
        width: parent.width
        spacing: 4
        readonly property int size: 40
        readonly property int perRow: Math.max(1, Math.floor((width + spacing) / (size + spacing)))
        Repeater {
            model: root.icons
            delegate: Rectangle {
                id: ic
                required property string modelData
                required property int index
                readonly property bool chosen: modelData === (root.icon || "folder")
                width: iconGrid.size; height: iconGrid.size; radius: 8
                color: ic.chosen ? root.c.sel : icHover.hovered ? root.c.hover : "transparent"
                border.width: root.inIcons && ic.index === root.iconAt ? 2 : 0
                border.color: root.c.primary
                Text {
                    anchors.centerIn: parent
                    text: Icons.g(ic.modelData)
                    font.family: Icons.familyLight; font.pixelSize: 20
                    color: ic.chosen ? (root.color || root.c.accent) : root.c.text
                }
                HoverHandler { id: icHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: { root.inIcons = true; root.iconAt = ic.index; root.icon = ic.modelData } }
            }
        }
    }
    Flow {
        width: parent.width
        spacing: 10
        layoutDirection: Qt.RightToLeft
        AppPanelButton { c: root.c; keys: ["Esc"]; label: "Cancel"; onClicked: root.close() }
        AppPanelButton { c: root.c; keys: ["Enter"]; label: root.busy ? "Saving…" : "Save"; strong: true; onClicked: root.save() }
    }
}
