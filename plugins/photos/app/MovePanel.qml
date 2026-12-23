import QtQuick
import qs
import qs.kit
import "Words.js" as Words

// m: photos into a folder, as Notes' (its MovePanel). The folders under a field: typing narrows them, ↑ ↓ pick one, ⏎
// moves the photos there; a name no folder has is offered as a new one. Esc or a click outside: nothing moves
AppPanel {
    id: root
    required property var store
    property var photos: []
    property var done: null
    property int current: 0
    property var chosen: null           // the option at current, and what was typed then
    property string typedThen
    function pick(i) { current = i; chosen = options[i] || null; typedThen = typed }
    visible: done !== null
    cardWidth: 440
    onOutsideTapped: answer(null)
    signal closed()

    // then(folder, isNew)
    function ask(list, then) {
        photos = list
        done = then
        field.text = ""
        pick(0)
        field.input.forceActiveFocus()
    }
    function answer(option) {
        const d = done
        done = null
        if (option && d) d(option.folder, option.made === true)
        closed()
    }

    readonly property string typed: field.text.trim().replace(/^\/+|\/+$/g, "")
    // The one all of them are in already, which isn't offered
    readonly property string here: {
        const f = photos.length ? Words.folder(photos[0].file) : ""
        return photos.every(p => Words.folder(p.file) === f) ? f : "\u0000"
    }
    readonly property var options: {
        const t = typed.toLowerCase(), folders = store.folders.filter(f => f.kind === "folder")
        const all = [{ folder: "", label: "Pictures, in no folder", glyph: "images" }]
            .concat(folders.filter(f => !f.hidden).map(f => ({ folder: f.folder, label: f.folder, glyph: "folder" })),
                    [{ folder: "Wallpapers", label: "Wallpapers", glyph: "wallpaper", note: "a copy" }],
                    folders.filter(f => f.hidden).map(f => ({ folder: f.folder, label: f.folder, glyph: "eye-off", note: "hidden" })))
        const shown = all.filter(o => o.folder !== here && (!t || o.label.toLowerCase().includes(t)))
        if (typed && !store.folders.some(f => f.folder.toLowerCase() === t))
            shown.push({ folder: typed, label: "New folder “" + typed + "”", glyph: "folder-plus", made: true })
        return shown
    }
    // Typed: the folder of that name, else the first. The library changed under it: the same folder as before, and none if it
    // has gone, so that ⏎ never moves to one that wasn't picked
    onOptionsChanged: {
        const same = chosen !== null && typed === typedThen
        const exact = options.findIndex(o => !o.made && o.folder.toLowerCase() === typed.toLowerCase())
        const at = same ? options.findIndex(o => o.folder === chosen.folder) : Math.max(0, exact)
        if (at < 0) current = -1; else pick(at)
    }

    AppField {
        id: field
        c: root.c
        width: parent.width
        label: "Move " + Words.photos(root.photos.length) + " to"
        hint: "type to find, or a new name"
        keyFilter: e => {
            if (e.key === Qt.Key_Down) root.pick(Math.min(root.options.length - 1, root.current + 1))
            else if (e.key === Qt.Key_Up) root.pick(Math.max(0, root.current - 1))
            else return
            e.accepted = true
        }
        onAccepted: if (root.options[root.current]) root.answer(root.options[root.current])
        onEscaped: root.answer(null)
    }
    ListView {
        id: list
        TouchScroll { view: list }
        width: parent.width
        height: Math.min(contentHeight, 36 * 7)
        clip: true
        spacing: 2
        model: root.options
        currentIndex: root.current
        onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
        boundsBehavior: Flickable.StopAtBounds
        delegate: AppRow {
            id: row
            required property var modelData
            required property int index
            width: list.width
            implicitHeight: 34
            c: root.c
            selected: index === root.current
            active: true
            TapHandler { onTapped: root.answer(row.modelData) }
            Text {
                id: glyph
                x: 12; width: 16
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                text: Icons.g(row.modelData.glyph)
                font.family: Icons.family; font.pixelSize: 14
                color: row.selected ? root.c.accent : root.c.dim
            }
            Text {
                anchors.left: glyph.right; anchors.leftMargin: 10
                anchors.right: note.left; anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                elide: Text.ElideMiddle
                text: row.modelData.label
                font.family: root.c.font; font.pixelSize: Theme.size.body
                color: row.selected ? root.c.title : root.c.text
            }
            Text {
                id: note
                anchors.right: parent.right; anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                text: row.modelData.note || ""
                font.family: root.c.font; font.pixelSize: Theme.size.small
                color: root.c.faint
            }
        }
    }
    Row {
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            glyph: "folder-input"; label: "Move"; cap: "⏎"
            opacity: root.options[root.current] ? 1 : 0.4
            onClicked: if (root.options[root.current]) root.answer(root.options[root.current])
        }
        AppButton { c: root.c; large: true; quiet: true; panelAnswer: true; label: "Cancel"; cap: "Esc"; onClicked: root.answer(null) }
    }
}
