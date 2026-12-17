import QtQuick
import qs
import "notefx.js" as NoteFx
import "TrackColors.js" as TrackColors

// The tiles of the notes' own effects (#5367, Jari's pick A of three mockups): on each note of a group, at its start, a
// tile in the group's colour with its letter, so the notes that share an effect show at a glance; the open group's
// notes outlined in its colour. A click on a tile opens the group's tab in the bottom panel and selects its notes. A
// note too short for the tile (a small zoom, a hi-hat) gets a stripe in the colour along its top instead, which isn't a
// button: a press there is the note's, as anywhere else on it. Lives in the roll's Flickable over the pencil, in content
// coordinates, as RollRegions does; RollCanvas draws the notes under it.
Item {
    id: tiles
    required property Item roll
    property int open: 0                    // the group whose tab is open (Song.noteFx), outlined
    signal picked(int id)

    readonly property var track: roll.track
    readonly property int tileW: 14
    function colorOf(id) { return TrackColors.ofNoteFx(roll.noteColor, id) }

    // The notes of a group the track has, with their rows: only they get an item
    readonly property var shown: {
        const out = [], t = tiles.track
        if (!t || !t.noteFx) return out
        const have = {}
        for (const g of t.noteFx) have[g.id] = true
        const rowOf = {}
        for (let i = 0; i < roll.rows.length; i++) rowOf[roll.rows[i].key] = i
        for (let i = 0; i < roll.work.length; i++) {
            const n = roll.work[i]
            if (n.fx && have[n.fx] && rowOf[n.key] !== undefined) out.push({ i: i, n: n, row: rowOf[n.key] })
        }
        return out
    }

    Repeater {
        model: tiles.shown
        delegate: Item {
            id: note
            required property var modelData
            readonly property var n: modelData.n
            readonly property color col: tiles.colorOf(n.fx)
            readonly property real nw: Math.max(3, n.len * tiles.roll.ppb - 1)
            // Room for the tile and a little of the note beside it
            readonly property bool roomy: nw >= tiles.tileW + 8 && height >= 10
            objectName: "noteFx:" + modelData.i
            x: n.t * tiles.roll.ppb
            y: modelData.row * tiles.roll.rowH + 1
            width: nw; height: tiles.roll.rowH - 2

            Rectangle {
                visible: note.n.fx === tiles.open
                anchors.fill: parent
                radius: Math.min(4, width / 2, height / 2)
                color: "transparent"
                border.width: 1.5
                border.color: note.col
            }
            Rectangle {
                visible: !note.roomy
                width: parent.width; height: 3; radius: 1.5
                color: note.col
            }
            Rectangle {
                id: tile
                visible: note.roomy
                objectName: "noteFxTile:" + note.modelData.i
                x: 2
                anchors.verticalCenter: parent.verticalCenter
                width: tiles.tileW; height: Math.min(tiles.tileW, parent.height - 4); radius: 3
                color: hover.hovered ? Qt.lighter(note.col, 1.15) : note.col
                Text {
                    anchors.centerIn: parent
                    text: NoteFx.letter(note.n.fx)
                    font.family: tiles.roll.c.font; font.pixelSize: 10; font.weight: Font.Bold
                    // Dark on the colour, which is always a light one (TrackColors keeps it 60–68 % light)
                    color: "#15121c"
                }
                HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                // A MouseArea, not a TapHandler, so the press is the tile's and the pencil under it never sees it
                MouseArea {
                    anchors.fill: parent
                    onClicked: tiles.picked(note.n.fx)
                }
            }
        }
    }
}
