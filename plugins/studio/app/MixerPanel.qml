import QtQuick
import qs

// The bottom panel's Mixer page (#5322): every track's column (MixerColumn.qml) side by side, the master's after them
// (with the shared reverb and delay, #5339),
// so the whole song's balance is set with the roll still in sight above. The columns change the track as the track
// panel's mix does (Song.setTrack, one undo step a turn). Too many to fit scroll sideways with the wheel or a drag; the
// picked track's column is scrolled into sight.
Item {
    id: panel
    required property QtObject c
    property var tracks: []
    property var project: null              // the song: the master's shared reverb and delay
    property int picked: 0
    property var levels: ({})               // the engine's peaks by track id (Engine.qml)
    property real peak: 0                   // the song's
    property var ghosts: ({})
    property int armed: -1                  // the armed audio track's id, and its input's level (#5318)
    property real inputPeak: 0
    signal pick(int i)
    signal arm(int i)
    signal edit(int i, var changes)
    signal editSong(var changes)            // the master's reverb and delay (Song.setSong)
    signal started()
    signal finished()
    signal effects(int i)
    objectName: "mixerPanel"

    Flickable {
        id: flick
        anchors.fill: parent
        contentWidth: row.width
        contentHeight: height
        clip: true
        interactive: contentWidth > width
        flickableDirection: Flickable.HorizontalFlick
        boundsBehavior: Flickable.StopAtBounds
        // Only sideways: the bottom panel's own wheel handler isn't reached over the columns, so it is taken here
        WheelHandler {
            enabled: flick.interactive
            onWheel: e => flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width,
                                                                flick.contentX - (e.angleDelta.x || e.angleDelta.y) / 2))
        }

        Row {
            id: row
            height: flick.height
            spacing: 6
            // The columns by count, each reading its track, as TrackList's rows (#5317): a new list each edit (Song.qml
            // makes one) would build every column again, and a knob being dragged would go with its column
            Repeater {
                id: cols
                model: panel.tracks.length
                delegate: MixerColumn {
                    required property int index
                    height: row.height
                    c: panel.c
                    track: panel.tracks[index] || null
                    picked: index === panel.picked
                    peak: track ? panel.levels[String(track.id)] || 0 : 0
                    ghosts: panel.ghosts
                    armed: track !== null && track.id === panel.armed
                    inputPeak: armed ? panel.inputPeak : 0
                    onArm: panel.arm(index)
                    onPick: panel.pick(index)
                    onEdit: changes => panel.edit(index, changes)
                    onStarted: { panel.pick(index); panel.started() }
                    onFinished: panel.finished()
                    onEffects: panel.effects(index)
                }
            }
            Rectangle { width: 1; height: row.height - 12; y: 6; color: panel.c.divider }
            MixerColumn {
                height: row.height
                c: panel.c
                master: true
                peak: panel.peak
                project: panel.project
                onEdit: changes => panel.editSong(changes)
                onStarted: panel.started()
                onFinished: panel.finished()
            }
        }
    }

    // The picked column in sight: picked with ↑ ↓ or Track ◀ ▶ past the panel's edge
    function reveal() {
        const it = cols.itemAt(picked)
        if (!it || !flick.interactive) return
        if (it.x < flick.contentX) flick.contentX = it.x
        else if (it.x + it.width > flick.contentX + flick.width) flick.contentX = it.x + it.width - flick.width
    }
    onPickedChanged: reveal()
    function toEnd() { if (flick.interactive) flick.contentX = flick.contentWidth - flick.width }
}
