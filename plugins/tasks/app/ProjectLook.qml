import QtQuick
import qs
import qs.kit

// A project's icon and colour (#3882), from its menu: the theme's colours as swatches, then any Lucide icon, searched
// (IconPicker, #4814), and how the project will look over them. A click picks, Save keeps both by `tasks list-look`
// (lib/look.py: files in the list's folder, so the Hub syncs them), with its Undo in the toast and ⌘Z. Keys: typing
// searches the icons, Tab goes round the colours, the search and the icons, ↑ ↓ between them, the arrows (h j k l) in
// the colours and the icons; ⏎ saves, Esc leaves it as it was.
AppPanel {
    id: root
    required property var app           // the window: load(), keepList(), keysBack()
    required property var cli
    required property var toast
    required property var undos
    property var list: null             // the sidebar's source: { id, name, glyph, tint }
    property var colors: []             // [{ name, color }], `tasks list-look --palette`
    property var icons: []              // the icons offered first, `tasks list-look --palette`
    property string icon: ""
    property string color: ""
    property int colorAt: 0
    readonly property bool inColors: activeFocus    // the panel itself has the keys: the colours' row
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
        visible = true
        picker.reset()
        picker.focusField()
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
    // The colours' keys (the panel has the focus there), and Tab from the picker's field and grid. A key that moves
    // nothing changes nothing: a colour from outside the palette (#RRGGBB, a CalDAV one) stays through ⇧, Space or ↑
    Keys.onPressed: e => {
        const k = e.key
        if (k === Qt.Key_Escape) close()
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) { if (!e.isAutoRepeat) save() }     // not the ⏎ still held from the menu (#4599)
        else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) {
            // Round the three: colours → search → icons → colours, ⇧Tab the other way
            const zone = inColors ? 0 : picker.inGrid ? 2 : 1
            const to = (zone + (k === Qt.Key_Tab ? 1 : 2)) % 3
            if (to === 0) forceActiveFocus(); else if (to === 1) picker.focusField(); else picker.focusGrid()
        } else if (inColors) {
            let to = colorAt
            if (k === Qt.Key_Left || k === Qt.Key_H) to = Math.max(0, colorAt - 1)
            else if (k === Qt.Key_Right || k === Qt.Key_L) to = Math.min(swatches.length - 1, colorAt + 1)
            else if (k === Qt.Key_Down || k === Qt.Key_J) picker.focusField()
            else if (picker.printable(e)) picker.type(e.text)
            if (to !== colorAt) { colorAt = to; color = swatches[to].color }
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
                    border.color: root.inColors && sw.index === root.colorAt ? root.c.primary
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
                TapHandler { onTapped: { root.forceActiveFocus(); root.colorAt = sw.index; root.color = sw.modelData.color } }
            }
        }
    }
    Text {
        text: "ICON"
        font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.demibold; font.letterSpacing: 1.1
        color: root.c.faint
    }
    IconPicker {
        id: picker
        c: root.c
        width: parent.width
        rows: root.height < 640 ? 3 : 5     // a short window keeps Save in sight with less scrolling
        suggested: root.icons
        icon: root.icon
        tint: root.color || root.c.accent
        onPicked: name => root.icon = name
        onAccepted: root.save()
        onEscaped: root.close()
        onUp: root.forceActiveFocus()
    }
    // The answers as PrintPanel's (#4927, #4970): the kit's large pills with their keys as caps, the one it leads to first
    Row {
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            glyph: "check"; label: root.busy ? "Saving…" : "Save"; cap: "⏎"
            onClicked: root.save()
        }
        AppButton {
            c: root.c; large: true; panelAnswer: true
            glyph: "x"; label: "Cancel"; cap: "Esc"
            onClicked: root.close()
        }
    }
}
