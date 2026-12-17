import QtQuick
import qs

// The bottom panel's Mixer page (#5322): every track's column (MixerColumn.qml) side by side, the master's after them,
// so the whole song's balance is set with the roll still in sight above. The columns change the track as the track
// panel's mix does (Song.setTrack, one undo step a turn). Too many to fit scroll sideways with the wheel or a drag; the
// picked track's column is scrolled into sight.
Item {
    id: panel
    required property QtObject c
    property var tracks: []
    property int picked: 0
    property var levels: ({})               // the engine's peaks by track id (Engine.qml)
    property real peak: 0                   // the song's
    property var ghosts: ({})
    signal pick(int i)
    signal edit(int i, var changes)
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
            Repeater {
                id: cols
                model: panel.tracks
                delegate: MixerColumn {
                    required property var modelData
                    required property int index
                    height: row.height
                    c: panel.c
                    track: modelData
                    picked: index === panel.picked
                    peak: panel.levels[String(modelData.id)] || 0
                    ghosts: panel.ghosts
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
}
