import QtQuick
import Quickshell
import qs.kit

// Where Studio is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the song open, the track
// picked, the marker, the grid, the bottom panel's page, and the roll's or the lane's zoom and scroll. The song itself is
// its file's, saved as you go. After the user closed the window nothing stays: the newest song opens, as before. The
// engine reads the songs first; a song gone meanwhile leaves the newest one, as it opens. Nothing plays by itself.
Scope {
    id: root
    required property var studio            // Studio.qml
    readonly property var song: studio.songModel
    readonly property var view: studio.audioTrack ? studio.audioLane : studio.pianoRoll
    readonly property bool live: place.live
    property var kept: null

    function close() { place.close() }
    function leave() { place.leave() }

    AppPlace {
        id: place
        name: "studio"
        wait: true
        state: {
            const s = root.studio, t = root.song.track
            // No song while one is being renamed or moved to the trash (SongFiles)
            return { song: root.song.path, track: t ? t.id : -1, marker: s.marker, grid: s.grid,
                     // A note group's page goes with its notes' selection
                     page: s.notesPage ? "effects" : s.panelPage, view: root.view.place() }
        }
        onLoaded: k => {
            if (k && k.song) { root.kept = k; root.studio.wanted = k.song }
            else place.done()
        }
    }
    // A song has come, this one or another
    Connections { target: root.song; enabled: root.kept !== null; function onOpensChanged() { Qt.callLater(root.putBack) } }
    function putBack() {
        const k = kept, s = studio
        if (!k) return
        kept = null
        if (song.path === k.song && song.project) {
            const i = song.project.tracks.findIndex(t => t.id === k.track)
            if (i >= 0) song.pick(i)
            s.marker = Math.max(0, Math.min(song.beats, k.marker || 0))
            if (k.grid > 0) s.grid = k.grid
            if (["sound", "effects", "mixer", "master"].indexOf(k.page) >= 0) s.showPage(k.page)
            if (i >= 0 && k.view) view.resume(k.view)
        }
        place.done()
    }
}
