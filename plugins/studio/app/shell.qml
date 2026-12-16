import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Studio, Nightdrive's music app: notes drawn with a pencil on tracks, played by Studio's own synth, drum machines and a
// SoundFont's instruments (README.md). This file is only the window and its engine; Studio.qml is what's in it.
ShellRoot {
    FloatingWindow {
        id: win
        title: "Studio"
        implicitWidth: 1280
        implicitHeight: 820
        color: studio.look.bg
        onClosed: studio.leave()

        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        Engine { id: engine }

        Studio {
            id: studio
            anchors.fill: parent
            engine: engine
            folder: Quickshell.env("STUDIO_SONGS") || (Quickshell.env("HOME") + "/Music/Studio")
        }

        IpcHandler {
            target: "studio"
            function play(): void { studio.play() }
            function stop(): void { studio.stop() }
            function restart(): void { studio.restart() }
            // For checks: where the song plays, or the marker when it doesn't
            function position(): string { return JSON.stringify({ playing: studio.engine.playing, beat: studio.engine.beat, marker: studio.marker }) }
            function newSong(): void { studio.newSong() }
            function songs(): void { studio.openSongs() }
            function openSettings(): void { studio.showSettings = true }
            // For checks and screenshots: the song as the window holds it
            function song(): string { return JSON.stringify(studio.project) }
            function trackMenu(i: int): void { studio.trackMenu(i) }
        }
        // kit/app.sh's stop (`nightstudio quit`, restart) asks this first, before it kills the window
        IpcHandler { target: "leave"; function quit(): void { studio.leave() } }

        Shortcut { sequence: "Ctrl+Q"; onActivated: studio.leave() }
    }
}
