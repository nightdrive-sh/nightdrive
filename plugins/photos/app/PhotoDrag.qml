import QtQuick
import qs

// Photos dragged onto the sidebar: they follow the pointer, a few of them fanned out with how many there are, and the
// row under it that would take them lights. Where the sidebar isn't in sight (a narrow window, a photo open over it) it
// slides in for as long as the drag lasts (shell.qml's drawer, by `active`).
Item {
    id: root
    required property QtObject c
    required property var store
    required property var acts
    property var bar: null                  // the NavSidebar in sight now
    property var photos: []
    readonly property bool active: photos.length > 0
    property var shown: []                  // those drawn, the one pressed on top
    property point pos
    readonly property string none: "\u0000"     // no view's name
    readonly property string target: active && bar ? bar.dropView : none
    z: 20
    visible: active
    x: pos.x + 8; y: pos.y + 8

    function start(list, first) {
        if (acts.inTrash || !store.ready || !list.length) return false
        shown = [first].concat(list.filter(p => p !== first).slice(0, 2)).reverse()
        photos = list
        return true
    }
    function over(p) {
        pos = p
        if (!bar) return
        const row = bar.dropAt(p), view = row ? row.view : none
        bar.dropView = row && acts.takes(view, photos) ? view : none
        // Rested on, a folder with folders in it unfolds
        if (!row || !row.folds || row.unfolded) unfold.stop()
        else if (unfold.view !== view || !unfold.running) { unfold.view = view; unfold.restart() }
    }
    // The sidebar slid in, or its rows moved, under a pointer that stays
    onBarChanged: if (active && bar) Qt.callLater(() => { if (active) over(pos) })
    Timer { id: unfold; property string view; interval: 700; onTriggered: if (root.active && root.bar) root.bar.place.fold(view) }
    function end() {
        const to = target, list = photos
        cancel()
        if (to !== none) acts.put(list, to)
    }
    function cancel() { unfold.stop(); if (bar) bar.dropView = none; photos = [] }

    Repeater {
        model: root.shown
        Rectangle {
            id: card
            required property var modelData
            required property int index
            readonly property real shape: modelData.width && modelData.height ? Math.max(0.5, Math.min(2, modelData.width / modelData.height)) : 4 / 3
            width: 92 * Math.min(1, shape); height: width / shape
            rotation: (root.shown.length - 1 - index) * 5 - 2
            color: root.c.raised
            border.color: root.c.solid
            Image {
                anchors.fill: parent; anchors.margins: 1
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                source: root.store.thumb(card.modelData, "small", root.store.drawnCount)
            }
        }
    }
    Rectangle {
        visible: root.photos.length > 1
        x: -8; y: -8
        width: Math.max(22, number.implicitWidth + 12); height: 22; radius: 11
        color: root.c.primary
        Text {
            id: number
            anchors.centerIn: parent
            textFormat: Text.PlainText
            text: root.photos.length
            font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
            color: root.c.solid
        }
    }
}
