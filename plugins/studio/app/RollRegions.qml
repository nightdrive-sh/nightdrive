import QtQuick
import qs
import qs.kit
import "regions.js" as Regions
import "select.js" as Select
import "notefx.js" as NoteFx
import "TrackColors.js" as TrackColors

// The roll's linked copies (#5323, regions.js): ⌘V of the track's own notes pastes a copy linked to them, an edit in any
// copy is in all of them, and Unlink makes one the track's own. Above its rows (bandOf) each region has a
// tab with its pattern's letter in the pattern's colour (the source's tab filled, a copy's outlined, its notes dimmed by
// RollCanvas): a click selects its notes, a right click gives its menu. Lives in the roll's Flickable, in content
// coordinates; the roll calls paste(), pastePlain() and unlinkSelected().
Item {
    id: rr
    required property QtObject c
    required property Item roll
    property real viewY: 0
    readonly property int tabH: 20

    // A pattern's colour: the track's turned round the wheel by the pattern's id (TrackColors), the same on its source
    // and every copy, so what is linked to what shows at a glance
    function colorOf(pattern) { return TrackColors.of(roll.noteColor, pattern + 1) }

    // A region's rows: from its highest note's row to its lowest, in content pixels ({ y, h }), so a copy of the hi-hats
    // doesn't look as if the kick and snare under them were in it. null when none of its keys has a row (the whole height)
    function bandOf(span) {
        let r0 = -1, r1 = -1
        for (let i = 0; i < roll.rows.length; i++) {
            if (span.keys.indexOf(roll.rows[i].key) < 0) continue
            if (r0 < 0) r0 = i
            r1 = i
        }
        return r0 < 0 ? null : { y: r0 * roll.rowH, h: (r1 - r0 + 1) * roll.rowH }
    }

    // ⌘V: a linked copy at the marker when the notes copied can be linked (this track's own notes, or a whole region's),
    // else a copy of their own. The copy's notes selected.
    function paste() {
        const cl = roll.clipFrom
        if (!cl || roll.mode !== "" || !roll.track) return pastePlain()
        const at = Math.min(roll.marker, roll.beats - roll.grid)
        const r = Regions.pasteLinked(roll.track, cl, at, roll.grid, roll.beats)
        if (!r) return pastePlain()
        if (r.error) { roll.message(r.error); return false }
        cl.link = r.link                    // the next ⌘V links the same pattern, whatever it has become
        roll.work = r.track.notes
        roll.sel = r.sel
        roll.commitLinked(r.track)
        markerAfter(at)
        return true
    }

    // ⌘⌥V (or notes that can't be linked): a copy of their own, which stays the track's even inside a linked copy
    function pastePlain() {
        if (!roll.clip.length) return false
        // Notes with their own effects (#5367) bring the groups along, under new ids where the track's are another
        // group's (notefx.js forPaste); the commit's carry (EditView) adds what the track lacks
        const cl = roll.clipFrom, f = NoteFx.forPaste(roll.clip, cl ? cl.fx : null, roll.track)
        if (cl) cl.pasted = { track: roll.track.id, fx: f.carry }
        const at = Math.min(roll.marker, roll.beats - roll.grid)
        const r = Select.paste(roll.work, f.clip, at, roll.beats, roll.drums ? roll.rows.map(x => x.key) : null)
        if (Regions.linked(roll.track)) for (const i of r.sel) r.notes[i] = Object.assign({}, r.notes[i], { r: 0 })
        if (!roll.edit(r.notes, r.sel)) return false
        markerAfter(at)
        return true
    }

    // The marker to the pasted copy's end, the next bar's start (#5421, Select.afterPaste), and in sight, so the next
    // ⌘V goes on right after it. Not an undo step, as no move of the marker is.
    function markerAfter(at) {
        const b = Select.afterPaste(roll.work, roll.sel, at, roll.beatsPerBar, roll.beats)
        roll.moveMarker(b)
        roll.reveal(b)
    }

    // u: the selected notes' copies made the track's own
    function unlinkSelected() { return unlink(Regions.ofNotes(roll.work, roll.sel)) }
    function unlink(ids) {
        if (!ids.length || roll.mode !== "") return false
        roll.commitLinked(Regions.unlink(roll.track, ids))
        return true
    }
    function selectRegion(id) { if (roll.mode === "") roll.sel = Regions.notesOf(roll.work, id) }
    function removeRegion(id) {
        if (roll.mode !== "") return
        roll.sel = []
        roll.commitLinked(Regions.remove(roll.track, id))
    }

    Repeater {
        model: rr.roll.spans
        delegate: Rectangle {
            id: tab
            required property var modelData
            readonly property color tint: rr.colorOf(modelData.pattern)
            // Above its rows, or under them when that is out of sight
            readonly property var band: rr.bandOf(modelData)
            x: modelData.start * rr.roll.ppb + 1
            y: !band ? rr.viewY + 3 : band.y - rr.tabH - 2 >= rr.viewY ? band.y - rr.tabH - 2 : band.y + band.h + 2
            width: Math.max(20, Math.min(label.implicitWidth + 12, modelData.len * rr.roll.ppb - 3))
            height: rr.tabH
            radius: 4
            clip: true
            color: modelData.source ? tint : Qt.rgba(tint.r, tint.g, tint.b, 0.22)
            border.width: modelData.source ? 0 : 1
            border.color: tint

            Row {
                id: label
                x: 5; anchors.verticalCenter: parent.verticalCenter
                spacing: 3
                Text {
                    text: Icons.g("link")
                    font.family: Icons.family; font.pixelSize: 11
                    color: tab.modelData.source ? rr.c.solid : tab.tint
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    text: tab.modelData.label
                    font.pixelSize: 11; font.bold: true
                    color: tab.modelData.source ? rr.c.solid : tab.tint
                    anchors.verticalCenter: parent.verticalCenter
                }
            }

            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                cursorShape: Qt.PointingHandCursor
                onClicked: m => {
                    if (m.button === Qt.RightButton) rr.openMenu(tab, Qt.point(m.x, m.y), tab.modelData)
                    else rr.selectRegion(tab.modelData.id)
                }
            }
        }
    }

    // ---- The region's menu: as every app's (kit/README.md › menus), what is done most first, what takes it away last

    property int menuRegion: 0
    function openMenu(item, pos, span) {
        menuRegion = span.id
        spot.parent = item
        spot.x = pos.x - 24
        spot.y = pos.y
        menu.open(spot, [
            { id: "select", text: "Select Notes", glyph: "mouse-pointer-click" },
            { id: "unlink", text: "Unlink", glyph: "unlink", keys: "u" },
            { id: "delete", text: span.source ? "Delete Source" : "Delete Copy", glyph: "trash-2", line: true }
        ])
    }
    // For checks over IPC: the menu of the n-th region (in the track's order)
    function testMenu(n) {
        const s = roll.spans[n]
        const tab = s ? rr.children.find(x => x.modelData && x.modelData.id === s.id) : null
        if (!tab) return false
        openMenu(tab, Qt.point(8, 10), s)
        return true
    }
    function act(id) {
        if (id === "select") selectRegion(menuRegion)
        else if (id === "unlink") unlink([menuRegion])
        else if (id === "delete") removeRegion(menuRegion)
    }

    Item { id: spot; width: 1; height: 0 }

    AppMenu {
        id: menu
        c: rr.c
        search: false
        menuWidth: 220
        onPicked: item => rr.act(item.id)
    }
}
