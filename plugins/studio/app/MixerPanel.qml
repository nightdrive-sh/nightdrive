import QtQuick
import qs

// The bottom panel's Mixer page (#5322): every track's column (MixerColumn.qml) side by side, the master's after them
// (with its effects, #5382), so the whole song's balance is set with the roll still in sight above. The columns change the track as the track
// panel's mix does (Song.setTrack, one undo step a turn). Too many to fit scroll sideways with the wheel or a drag; the
// picked track's column is scrolled into sight. The wheel, a touchpad and the bar under them scroll them (HScroll.qml,
// #5350), the bar only shown when they don't all fit.
Item {
    id: panel
    required property QtObject c
    property var tracks: []
    property var project: null              // the song: the master's effects
    property int picked: 0
    property var levels: ({})               // the engine's peaks by track id (Engine.qml)
    property real peak: 0                   // the song's
    property var touched: ({})              // the controls a touched hardware knob turns (Recorder.qml, #5424)
    property var ghosts: ({})
    property int armed: -1                  // the armed audio track's id, and its input's level (#5318)
    property real inputPeak: 0
    signal pick(int i)
    signal arm(int i)
    signal edit(int i, var changes)
    signal masterEffects()                  // the master's page asked for (#5382)
    signal started()
    signal finished()
    signal effects(int i)
    objectName: "mixerPanel"

    Flickable {
        id: flick
        // Room under the columns for the bar while there is one: the bottom panel clips what's past its edge
        anchors.fill: parent
        anchors.bottomMargin: hbar.canScroll ? 14 : 0
        contentWidth: row.width
        contentHeight: height
        clip: true
        // Moved by HScroll's wheel and bar: a drag here is the knobs'
        interactive: false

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
                    touched: panel.touched
                    armed: track !== null && track.id === panel.armed
                    inputPeak: armed ? panel.inputPeak : 0
                    onArm: panel.arm(index)
                    onPick: panel.pick(index)
                    onEdit: changes => panel.edit(index, changes)
                    onStarted: panel.started()   // the turned track stays unpicked (#5430)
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
                onEffects: panel.masterEffects()
            }
        }
    }

    HScroll {
        id: hbar
        c: panel.c
        view: flick
        area: panel
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
    }

    // The picked column in sight: picked with ↑ ↓ or Track ◀ ▶ past the panel's edge
    function reveal() {
        const it = cols.itemAt(picked)
        if (!it || !hbar.canScroll) return
        if (it.x < flick.contentX) flick.contentX = it.x
        else if (it.x + it.width > flick.contentX + flick.width) flick.contentX = it.x + it.width - flick.width
    }
    onPickedChanged: reveal()
    function toEnd() { hbar.scrollTo(hbar.room) }
}
