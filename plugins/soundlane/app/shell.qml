import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Soundlane, Nightdrive's music app: notes drawn with a pencil on tracks, played by Soundlane's own synth, drum machines and a
// SoundFont's instruments (README.md). This file is only the window and its engine; Studio.qml is what's in it.
ShellRoot {
    FloatingWindow {
        id: win
        title: "Soundlane"
        implicitWidth: 1280
        implicitHeight: 820
        color: studio.look.bg
        onClosed: { engine.send({ cmd: "quit" }); Qt.quit() }

        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        Engine { id: engine }

        Studio {
            id: studio
            anchors.fill: parent
            engine: engine
            folder: Quickshell.env("SOUNDLANE_SONGS") || (Quickshell.env("HOME") + "/Music/Soundlane")
        }

        IpcHandler {
            target: "soundlane"
            function play(): void { studio.play() }
            function stop(): void { studio.stop() }
            function newSong(): void { studio.newSong() }
            function songs(): void { studio.openSongs() }
            function openSettings(): void { studio.showSettings = true }
            // For checks and screenshots: the song as the window holds it
            function song(): string { return JSON.stringify(studio.project) }
        }

        Shortcut { sequence: "Ctrl+Q"; onActivated: { engine.send({ cmd: "quit" }); Qt.quit() } }
    }
}
