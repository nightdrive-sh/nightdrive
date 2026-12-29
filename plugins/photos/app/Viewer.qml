import QtQuick
import qs
import qs.kit
import "CloudWords.js" as CloudWords
import "Words.js" as Words

// A photo open over the whole window: the stage it is on (Stage), the bar over it, whose buttons fade while the pointer
// rests, and its info. The timeline stays under it, with the keys, and its picked photo is the one open.
Item {
    id: root
    required property QtObject c
    required property var store
    required property var grid
    required property var acts              // PhotoActions
    required property var ghost             // PhotoDrag
    signal menuAsked(Item item, point at)
    required property bool info             // the info panel shows (Place.qml keeps it)
    signal infoToggled()
    signal folderAsked(string folder, string file)

    property bool open: false
    readonly property var photo: stage.photo
    readonly property int index: open && photo ? grid.index : -1
    readonly property bool low: width < 720
    readonly property bool narrow: width < 520
    visible: open || stage.photo !== null

    function show(i) {
        const p = grid.photos[i]
        if (!p) return
        grid.pick(i)
        open = true
        grid.away = p.file
        stage.open(p, spot(i))
        wake()
    }
    function close() {
        if (!open) return
        open = false
        grid.reveal(grid.index)
        stage.close(spot(grid.index))
    }
    // The photo open is no more, and none takes its place
    function gone() { open = false; stage.close(null) }
    // The photo's tile in the stage
    function spot(i) {
        const r = grid.place(i)
        if (!r) return null
        const p = grid.mapToItem(stage, r.x, r.y)
        return Qt.rect(p.x, p.y, r.width, r.height)
    }
    function go(d) { to(Math.max(0, Math.min(grid.count - 1, grid.index + d))) }
    function to(i) {
        const d = Math.sign(i - grid.index), p = grid.photos[i]
        if (!open || !d || !p) return
        grid.pick(i)
        grid.away = p.file
        stage.show(p, d)
    }
    // The library changed under it: the same photo as it is now, or the one that took its place
    Connections {
        target: root.grid
        function onLayChanged() {
            if (!root.open) return
            const p = root.grid.photos[root.grid.index]
            if (!p) { root.gone(); return }
            const same = p.file === root.photo.file || root.grid.became[root.photo.file] === p.file     // moved, perhaps
            root.grid.away = p.file
            if (same) { if (p !== root.photo) stage.refresh(p); return }
            stage.show(p, 0)
        }
    }
    onPhotoChanged: store.look(open && info ? photo : null)
    onInfoChanged: store.look(open && info ? photo : null)
    readonly property alias stage: stage

    // The bar and the arrows show while the pointer moves or a key is pressed, and a little after
    property bool idle: false
    function wake() { idle = false; rest.restart() }
    Timer { id: rest; interval: 2200; onTriggered: root.idle = root.open && !bar.hovered }
    HoverHandler { onPointChanged: root.wake() }
    // The buttons under it aren't pressed through the photo
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; hoverEnabled: true; onWheel: e => e.accepted = true }

    Rectangle { anchors.fill: parent; color: "#0b0b10"; opacity: stage.shade }
    Stage {
        id: stage
        store: root.store
        quiet: root.idle
        // The info takes its side of the window, sliding in
        width: root.width - (root.low ? 0 : panel.shownPart * panel.width)
        height: root.height - (root.low ? panel.shownPart * panel.height : 0)
        after: root.open && root.index >= 0 ? root.grid.photos[root.index + 1] || null : null
        before: root.open && root.index > 0 ? root.grid.photos[root.index - 1] : null
        onTurn: d => root.go(d)
        canDrag: !root.acts.inTrash
        onDragged: at => { if (root.ghost.active || root.ghost.start([root.photo], root.photo)) root.ghost.over(at) }
        onDropped: root.ghost.end()
        onDragLost: root.ghost.cancel()
        onMenuAsked: at => root.menuAsked(stage, at)
        onClosed: root.grid.away = ""
    }

    Item {
        id: over
        width: stage.width
        height: root.height
        opacity: !root.open || root.idle ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: 220 } }
        visible: opacity > 0

        Rectangle {
            width: parent.width; height: 84
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.rgba(0.03, 0.03, 0.05, 0.8) }
                GradientStop { position: 1; color: Qt.rgba(0.03, 0.03, 0.05, 0) }
            }
        }
        Item {
            id: bar
            readonly property bool hovered: barHover.hovered
            x: 14; width: parent.width - 28; height: 64
            HoverHandler { id: barHover }
            AppHeaderButton {
                id: back
                anchors.verticalCenter: parent.verticalCenter
                c: root.c; glyph: "chevron-left"; glyphColor: root.c.text; tip: "Back"; keys: "Esc"
                onClicked: root.close()
            }
            Column {
                anchors.left: back.right; anchors.leftMargin: 8
                anchors.right: buttons.left; anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                spacing: 1
                Text {
                    width: parent.width
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    text: root.photo ? Regional.format(root.photo.taken.slice(0, 10), root.narrow ? "medium" : "long") + ", " + Regional.time(root.photo.taken.slice(11, 16)) : ""
                    font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
                    color: root.c.title
                }
                Text {
                    width: parent.width
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    text: Words.number(root.grid.index + 1) + " of " + Words.photos(root.grid.count)
                          + (root.photo && root.photo.left !== undefined ? "  ·  " + Words.left(root.photo.left) : "")
                    font.family: root.c.font; font.pixelSize: Theme.size.small
                    color: root.c.text; opacity: 0.8            // over any photo: dim is for the window's ground
                }
            }
            Row {
                id: buttons
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                AppBarButton {
                    anchors.verticalCenter: parent.verticalCenter
                    c: root.c
                    glyph: stage.zoomed ? "minimize-2" : "maximize-2"
                    label: stage.zoomed ? Math.round(stage.zoom / stage.real100 * 100) + " %" : "Fit"
                    tip: stage.zoomed ? "The whole photo" : stage.real100 > 1.15 ? "Pixel for pixel" : "Larger"; keys: "z"; tipAlign: "right"
                    onClicked: stage.toggle()
                }
                AppHeaderButton {
                    c: root.c; glyph: "info"; glyphColor: root.c.text; picked: root.info
                    tip: root.info ? "Hide the info" : "Info"; keys: "i"; tipAlign: "right"
                    onClicked: root.infoToggled()
                }
                AppHeaderButton {
                    c: root.c; glyph: root.acts.inTrash ? "undo-2" : "folder-input"; glyphColor: root.c.text
                    tip: root.acts.inTrash ? "Restore" : "Move to a folder"; keys: root.acts.inTrash ? "u" : "m"; tipAlign: "right"
                    onClicked: if (root.acts.inTrash) root.acts.restore([root.photo]); else root.acts.askMove()
                }
                AppHeaderButton {
                    c: root.c; glyph: "trash-2"; glyphColor: root.c.text
                    tip: root.acts.inTrash ? "Delete for good" : "Move to Trash"; keys: "d"; tipAlign: "right"
                    onClicked: root.acts.remove()
                }
            }
        }
        component Arrow: Rectangle {
            id: arrow
            required property int d
            property string glyph
            anchors.verticalCenter: parent.verticalCenter
            visible: !root.narrow && root.index + d >= 0 && root.index + d < root.grid.count
            width: 44; height: 44; radius: 22
            color: hover.hovered ? root.c.sel : Qt.rgba(0.04, 0.04, 0.06, 0.5)
            Text {
                anchors.centerIn: parent
                textFormat: Text.PlainText
                text: Icons.g(arrow.glyph); font.family: Icons.family; font.pixelSize: 20; color: root.c.text
            }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler { gesturePolicy: TapHandler.ReleaseWithinBounds; onTapped: root.go(arrow.d) }
        }
        Arrow { d: -1; glyph: "chevron-left"; anchors.left: parent.left; anchors.leftMargin: 14 }
        Arrow { d: 1; glyph: "chevron-right"; anchors.right: parent.right; anchors.rightMargin: 14 }
    }
    // Apart from the bar, as it stays when that fades
    // On a ground of its own: a photo under it may be of any colour
    Rectangle {
        id: said
        readonly property bool coming: !!root.photo && stage.front.sharp && store.coming(root.photo, store.pictureCount)
        // Its first second has no number yet, nor has one that waits for another's fetch
        readonly property var far: coming && store.fetching && store.fetching.file === root.photo.file && store.fetching.got ? store.fetching : null
        visible: root.open && (stage.front.failed || coming)
        anchors.horizontalCenter: stage.horizontalCenter
        anchors.bottom: stage.bottom; anchors.bottomMargin: 20
        width: Math.min(stage.width - 24, Math.max(words.implicitWidth, coming ? 240 : 0) + 32)
        height: lines.height + 22
        radius: 12
        color: Qt.rgba(0, 0, 0, 0.62)
        Column {
            id: lines
            anchors.centerIn: parent
            width: parent.width - 32
            spacing: 9
            Text {
                id: words
                width: parent.width
                horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: said.coming ? "Downloading from the cloud…" + (said.far ? "  " + CloudWords.size(said.far.got) + " of " + CloudWords.size(said.far.of) : "") : root.photo && !root.photo.here ? "This photo can’t be downloaded from the cloud now" : "This photo can’t be read" + (root.photo && store.has(root.photo) ? ": only its thumbnail shows" : "")
                font.family: root.c.font; font.pixelSize: Theme.size.body; color: Qt.rgba(1, 1, 1, 0.86)
            }
            AppProgress {
                visible: said.coming
                width: parent.width
                c: root.c
                ground: Qt.rgba(1, 1, 1, 0.18)
                busy: said.far === null
                value: said.far ? said.far.got / said.far.of : 0
            }
        }
    }

    InfoPanel {
        id: panel
        property real shownPart: root.open && root.info ? 1 : 0
        Behavior on shownPart { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        visible: shownPart > 0
        c: root.c
        store: root.store
        low: root.low
        acts: root.acts
        photo: root.photo
        width: root.low ? root.width : 290
        height: root.low ? Math.min(needs, root.height / 2) : root.height
        x: root.low ? 0 : root.width - width * shownPart
        y: root.low ? root.height - height * shownPart : 0
        onFolderAsked: folder => root.folderAsked(folder, root.photo.file)
    }
}
