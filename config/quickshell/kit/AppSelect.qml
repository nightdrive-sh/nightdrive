import QtQuick
import qs

// One of several, as a labelled field in AppField's frame that shows the pick and opens an AppMenu of the options under
// it (Files' printer, #4927): for a list that may be long or whose names are long, where AppChips would wrap into rows.
// Tab reaches it; a click, Space or ↓ opens the menu (on the pick, ↑ ↓ ⏎ there; a search line once there are more than
// searchFrom); ← → (h l) change the pick in place, as AppChips' do; ⏎ comes out as accepted (the panel's answer), Esc as
// escaped. An option's glyph shows before its name, in the field and in the menu; detail is quiet text at the menu row's
// right ("default"). An option's color is a dot before its name instead (Calendar's calendars, #4966).
FocusScope {
    id: root
    required property QtObject c
    property string label
    property string hint: ""            // after the label, smaller and grey, as AppField's
    property var options: []            // [{ id, name, glyph?, color?, detail? }]
    property string picked: ""          // the id
    property string placeholder: "Choose"
    property int searchFrom: 8          // more options than this: the menu has its search line
    // true: ⏎ and Esc go on to what holds it instead of out as accepted and escaped, for a select inside a form with
    // keys of its own (Contacts' line label, #4967: Esc leaves the editor, ⌘⏎ saves, ⏎ opens the menu there)
    property bool passesKeys: false
    readonly property var pickedOption: options.find(o => o.id === picked) || null
    readonly property bool isOpen: menu.shown
    signal accepted()
    signal escaped()
    activeFocusOnTab: true
    implicitWidth: 240
    implicitHeight: col.implicitHeight

    function step(n) {
        const i = options.findIndex(o => o.id === picked)
        if (options.length) picked = options[Math.max(0, Math.min(options.length - 1, i + n))].id
    }
    function open() {
        if (!options.length) return
        menu.open(box, options.map(o => ({ id: o.id, text: o.name, glyph: o.glyph || "", dot: o.color || "", detail: o.detail || "",
                                           tint: o.id === root.picked ? root.c.primary : undefined })),
                  Math.max(0, options.findIndex(o => o.id === picked)))
    }
    // h and l alone: with Ctrl or ⌘ they are the app's keys; a held ⏎ accepts once (#4599)
    Keys.onPressed: e => {
        const letter = !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))
        if (e.key === Qt.Key_Left || (letter && e.key === Qt.Key_H)) step(-1)
        else if (e.key === Qt.Key_Right || (letter && e.key === Qt.Key_L)) step(1)
        else if (e.key === Qt.Key_Down || e.key === Qt.Key_Space) open()
        else if (passesKeys) return
        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { if (!e.isAutoRepeat) accepted() }
        else if (e.key === Qt.Key_Escape) escaped()
        else return
        e.accepted = true
    }

    Column {
        id: col
        width: root.width
        spacing: 6
        Row {
            visible: root.label !== ""
            spacing: 8
            Text { id: title; textFormat: Text.PlainText; text: root.label; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.body }
            Text {
                visible: root.hint !== ""
                anchors.baseline: title.baseline
                textFormat: Text.PlainText
                text: root.hint; color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.caption
            }
        }
        Rectangle {
            id: box
            width: root.width; height: 32; radius: 7
            color: hover.hovered ? root.c.hover : "transparent"
            border.color: root.activeFocus || root.isOpen ? root.c.primary : root.c.line
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: { root.forceActiveFocus(); root.open() } }
            Text {
                id: glyph
                textFormat: Text.PlainText
                visible: root.pickedOption !== null && (root.pickedOption.glyph || "") !== "" && !dot.visible
                x: 10; anchors.verticalCenter: parent.verticalCenter
                text: visible ? Icons.g(root.pickedOption.glyph) : ""
                font.family: Icons.family; font.pixelSize: 14; color: root.c.dim
            }
            Rectangle {
                id: dot
                visible: root.pickedOption !== null && (root.pickedOption.color || "") !== ""
                x: 12; anchors.verticalCenter: parent.verticalCenter
                width: 9; height: 9; radius: 4.5
                color: visible ? root.pickedOption.color : "transparent"
            }
            // Plain text: an option's name may be somebody else's (a printer's own name on the network)
            Text {
                textFormat: Text.PlainText
                anchors.left: dot.visible ? dot.right : glyph.visible ? glyph.right : parent.left; anchors.leftMargin: 10
                anchors.right: chevron.left; anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                elide: Text.ElideRight
                text: root.pickedOption ? root.pickedOption.name : root.placeholder
                color: root.pickedOption ? root.c.text : root.c.faint
                font.family: root.c.font; font.pixelSize: Theme.size.body
            }
            Text {
                id: chevron
                textFormat: Text.PlainText
                anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                text: Icons.g(root.isOpen ? "chevron-up" : "chevron-down"); font.family: Icons.family; font.pixelSize: 14
                color: hover.hovered || root.isOpen ? root.c.text : root.c.dim
            }
        }
    }
    AppMenu {
        id: menu
        c: root.c
        search: root.options.length > root.searchFrom
        placeholder: root.label || "Search"
        menuWidth: Math.max(box.width, 240)
        offsetX: 0
        glyphs: root.options.some(o => !!o.glyph || !!o.color)      // none has a glyph or a dot: no window glyph stands in for it
        onPicked: item => root.picked = item.id
        // Back to the field, whose keys go on (⏎ prints in a panel)
        onClosed: root.forceActiveFocus()
    }
}
