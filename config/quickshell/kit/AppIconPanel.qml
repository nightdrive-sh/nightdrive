import QtQuick
import qs

// The icon and colour of a thing in an app's sidebar (Tasks' project, #3882; Home's group, #5127): the theme's colours as
// swatches, None first, then any Lucide icon, searched (IconPicker, #4814), and how the thing will look over them. A click
// picks; Save says saved() and stays up, busy if the app sets it, until the app calls close(). Keys: typing searches the
// icons, Tab goes round the colours, the search and the icons, ↑ ↓ between them, the arrows (h j k l) in the colours and
// the icons; ⏎ saves, Esc leaves it as it was.
// Colours are "#rrggbb", "" none. What is stored is the app's: colors are palette.json's, which its command gives it.
AppPanel {
    id: root
    property string title: ""           // the thing's name
    property string plain: "folder"     // its icon while it has none of its own
    property var colors: []             // [{ name, color }], palette.json
    property var icons: []              // the icons offered first
    property string icon: ""
    property string color: ""
    property int colorAt: 0
    readonly property bool inColors: activeFocus    // the panel itself has the keys: the colours' row
    property bool busy: false
    signal saved()                      // icon and color are the answer
    signal closed()                     // gone, saved or not: the keys go back to the app
    visible: false
    cardWidth: Math.min(560, width - 24)
    spacing: 16

    // The swatches: none first (the plain icon in the text's colour), then the palette's
    readonly property var swatches: [{ name: "None", color: "" }].concat(colors)

    function begin(name, nowIcon, nowColor) {
        title = name
        icon = nowIcon
        color = nowColor
        colorAt = Math.max(0, swatches.findIndex(s => s.color === color))
        visible = true
        picker.reset()
        picker.focusField()
    }
    function close() { visible = false; closed() }
    function cancel() { if (!busy) close() }
    function answer() { if (!busy && visible) saved() }

    onOutsideTapped: cancel()
    // The colours' keys (the panel has the focus there), and Tab from the picker's field and grid. A key that moves
    // nothing changes nothing: a colour from outside the palette (#RRGGBB, a CalDAV one) stays through ⇧, Space or ↑
    Keys.onPressed: e => {
        const k = e.key
        if (k === Qt.Key_Escape) cancel()
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) { if (!e.isAutoRepeat) answer() }     // not the ⏎ still held from the menu (#4599)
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
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(root.icon || root.plain)
            font.family: Icons.familyLight; font.pixelSize: 26
            color: root.color || root.c.dim
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, picker.width - 38)       // a long name is cut, not drawn over the card's edge
            textFormat: Text.PlainText; elide: Text.ElideRight
            text: root.title
            font.family: root.c.font; font.pixelSize: Theme.size.display; font.weight: Theme.weight.demibold
            color: root.c.title
        }
    }
    Text {
        textFormat: Text.PlainText
        text: "COLOUR"
        font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.demibold; font.letterSpacing: 1.1
        color: root.c.faint
    }
    // The kit's colour pick, as Calendar's (#4966)
    AppColorPick {
        c: root.c
        width: parent.width
        spacing: 8
        swatches: root.swatches
        current: root.swatches.findIndex(s => s.color === root.color)
        cursor: root.colorAt
        showCursor: root.inColors
        onClicked: i => { root.forceActiveFocus(); root.colorAt = i; root.color = root.swatches[i].color }
    }
    Text {
        textFormat: Text.PlainText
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
        onAccepted: root.answer()
        onEscaped: root.cancel()
        onUp: root.forceActiveFocus()
    }
    // The answers as PrintPanel's (#4927, #4970): the kit's large pills with their keys as caps, the one it leads to first
    Row {
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            glyph: "check"; label: root.busy ? "Saving…" : "Save"; cap: "⏎"
            onClicked: root.answer()
        }
        AppButton {
            c: root.c; large: true; panelAnswer: true
            glyph: "x"; label: "Cancel"; cap: "Esc"
            onClicked: root.cancel()
        }
    }
}
