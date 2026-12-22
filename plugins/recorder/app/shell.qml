import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Recorder, Nightdrive's window for recording from a microphone into ~/Recordings (lib/capture.py does the recording,
// as a process of its own, so it goes on with the window closed). While a recording is made the window is a low wide
// strip (RecordPane: the time, the level, the mic, Pause / Save / New); otherwise it is taller, with the recordings
// under the strip (RecordingList) and the picked one beside them (RecordingView), or in a narrow window on a page of its
// own. Record makes it the strip, Save tall again (WindowSize). The picked recording plays in AppAudio (the kit's), and
// RecordingActions renames, exports, shows and trashes it (or the ones RecordingMarks marked); TranscriptView, in the view, transcribes it. This file holds the window together: the layout, the keys
// (their sheet: KeyHelp.qml) and the IPC the recorder command calls when something changed elsewhere.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Recorder"
        implicitWidth: size.tallW
        implicitHeight: size.tallH
        color: c.bg
        onClosed: Qt.quit()

        AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as Tasks' (#3977)
        Store {
            id: store
            onFailed: text => toast.show(text, { danger: true })
            onSaved: name => toast.show("Saved " + name)
        }
        KeyHelp { id: keyHelp }
        AppAudio {
            id: player
            app: "Recorder"
            path: store.current ? store.current.path : ""
            title: store.current ? store.current.name : ""
            duration: store.current ? store.current.duration : 0
            onFailed: text => toast.show(text, { danger: true })
        }
        // Playing into the microphone being recorded from would end up in the recording
        Connections { target: store; function onRecordingChanged() { if (store.recording) player.pause() } }
        RecordingActions {
            id: actions
            store: store
            player: player
            toast: toast
            prompt: namePanel
            exporter: exporter
        }
        RecordingMarks { id: marks; store: store }
        // g starts a pair, as in Files and Tasks: gg the newest
        property bool gPending: false
        Timer { id: gTimer; interval: 800; onTriggered: win.gPending = false }
        readonly property QtObject look: c

        // The strip while recording or paused, unless l showed the recordings (expanded, until the recording ends)
        property bool expanded: false
        readonly property bool strip: !store.idle && !expanded
        Connections { target: store; function onIdleChanged() { if (store.idle) win.expanded = false } }
        WindowSize { id: size; strip: win.strip }
        Component.onCompleted: if (win.strip) size.apply()

        // Wide (twoPaneMin and up): the list and the picked recording side by side. Narrow: the list, and the picked
        // one on a page of its own (⏎, a click), Esc back.
        readonly property int twoPaneMin: 720
        readonly property bool onePane: width < twoPaneMin
        property bool viewOpen: false
        onOnePaneChanged: viewOpen = false
        readonly property bool listFocused: !onePane || !viewOpen
        function open() { if (onePane && store.current) viewOpen = true }
        // The panel needs the tall window: from a paused strip, the recordings show (as l) first
        function pickMic() { if (store.recording) return; if (strip) expanded = true; mics.open() }

        IpcHandler {
            target: "recorder"
            function refresh(): void { store.refresh() }
            function openSettings(): void { settingsPanel.open() }   // the kit's `recorder settings`
        }

        Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }
        // The toast's Undo (a rename, a trash), and only an Undo: an export's toast offers Show, which ⌘Z mustn't run
        Shortcut { sequence: "Ctrl+Z"; onActivated: if (toast.action === "Undo") toast.act() }
        Shortcut { sequence: "Ctrl+,"; onActivated: settingsPanel.open() }

        ColumnLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            focus: true

            Keys.onPressed: e => {
                const k = e.key
                // A held key does one thing, only the moves repeat: d would trash the next ones too, n save a recording
                // on each repeat (#4785, as #4599)
                if (e.isAutoRepeat && [Qt.Key_Down, Qt.Key_Up, Qt.Key_J, Qt.Key_K, Qt.Key_Left, Qt.Key_Right].indexOf(k) < 0) { e.accepted = true; return }
                win.look.moved(e)                  // Tab and the arrows show the keys' frame (AppPointer)
                sheet.pressed(e)
                if (e.accepted) return
                const enter = k === Qt.Key_Return || k === Qt.Key_Enter
                // ⌘: Hyprland turns ⌘A into Ctrl+A, another ⌘ key may come as Meta
                const ctrl = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
                const shift = (e.modifiers & Qt.ShiftModifier) !== 0
                const gg = win.gPending && e.text === "g"
                win.gPending = false
                const tab = k === Qt.Key_Tab || k === Qt.Key_Backtab
                // Any other key with ⌘ or Ctrl held isn't the letter's, nor the arrow's: ⌘J went to the next recording
                if (ctrl && k !== Qt.Key_A && k !== Qt.Key_Backspace && (k !== Qt.Key_N || shift)) return
                if (k === Qt.Key_Space) store.toggle()
                else if (enter && !store.idle) store.save()
                else if (e.text === "n" || ctrl && k === Qt.Key_N) store.newOne()
                else if (e.text === "m") win.pickMic()
                else if (tab && !store.idle) win.expanded = !win.expanded
                else if (win.strip) return         // the rest are the recordings', which the strip doesn't show
                else if (gg) store.pickAt(0)
                else if (e.text === "g") { win.gPending = true; gTimer.restart() }
                else if (e.text === "G") store.pickAt(store.recordings.length - 1)
                // Marks (#4128), as in Files: v, ⇧↓ ⇧↑ (⇧J ⇧K) on the way, ⌘A all, Esc lets go; d and e take them all
                else if (e.text === "s") marks.toggle()      // s marks in every app (#4244)
                else if ((k === Qt.Key_Down && shift) || e.text === "J") marks.markMove(1)
                else if ((k === Qt.Key_Up && shift) || e.text === "K") marks.markMove(-1)
                else if (ctrl && k === Qt.Key_A) marks.all()
                // The recording the pointer last moved onto, else on from the one picked (AppLook.stepFrom, #4155)
                else if (k === Qt.Key_Down || k === Qt.Key_J) store.step(c.stepFrom(recordingList, store.index, 1) - store.index)
                else if (k === Qt.Key_Up || k === Qt.Key_K) store.step(c.stepFrom(recordingList, store.index, -1) - store.index)
                else if (e.text === "p") player.toggle()
                else if (k === Qt.Key_Left) player.skip(-player.step)
                else if (k === Qt.Key_Right) player.skip(player.step)
                else if (k === Qt.Key_F2 || e.text === "r") actions.rename()
                else if (e.text === "e") { if (marks.count) actions.exportAll(marks.recs); else actions.exportIt() }
                else if (e.text === "o") actions.show()
                else if (e.text === "t") view.transcribe()
                else if (e.text === "d" || k === Qt.Key_Delete || (k === Qt.Key_Backspace && (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))))
                    { if (marks.count) actions.trashAll(marks.recs); else actions.trash() }
                else if (k === Qt.Key_Home) store.pickAt(0)
                else if (k === Qt.Key_End) store.pickAt(store.recordings.length - 1)
                else if (enter || e.text === "l") win.open()
                else if ((k === Qt.Key_Escape || e.text === "h") && win.viewOpen) win.viewOpen = false
                else if (k === Qt.Key_Escape && marks.count) marks.clear()
                else return
                e.accepted = true
            }

            RecordPane {
                z: 1                               // its buttons' tips over the recordings below it
                Layout.fillWidth: true
                Layout.preferredHeight: implicitHeight
                c: win.look
                store: store
                mics: mics
                strip: win.strip
                canExpand: !store.idle
                expanded: win.expanded
                onPickMic: win.pickMic()
                onToggleList: win.expanded = !win.expanded
            }
            // No line under the recording's bar (#3977, as the other apps' headers)

            RowLayout {
                visible: !win.strip
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0
                AppPointer { c: win.look }         // the pointer hides the keys' frame

                RecordingList {
                    id: recordingList
                    visible: !win.onePane || !win.viewOpen
                    Layout.preferredWidth: win.onePane ? -1 : win.width < 1000 ? 300 : 340
                    Layout.fillWidth: win.onePane
                    Layout.fillHeight: true
                    c: win.look
                    app: win
                    store: store
                    marks: marks
                }
                Rectangle { visible: !win.onePane; Layout.fillHeight: true; implicitWidth: 1; color: win.look.divider }
                RecordingView {
                    id: view
                    visible: !win.onePane || win.viewOpen
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    c: win.look
                    store: store
                    player: player
                    actions: actions
                    onePane: win.onePane
                    onBack: win.viewOpen = false
                    onOpenSettings: settingsPanel.open()
                }
            }
        }

        MicPicker {
            id: mics
            behind: content
            c: win.look
            current: store.mic
            onPicked: node => store.pickMic(node)
            onVisibleChanged: if (!visible) content.forceActiveFocus()
        }
        AppPrompt {
            id: namePanel
            behind: content
            c: win.look
            onClosed: content.forceActiveFocus()
        }
        ExportPanel {
            id: exporter
            behind: content
            c: win.look
            store: store
            // One export, its file's name; several (the marked ones), how many and as what. Show: the first in Files
            onExported: rs => toast.show(rs.length > 1 ? "Exported " + rs.length + " recordings as " + exporter.formats[exporter.cursor].label
                                                       : "Exported " + rs[0].export.split("/").pop(),
                                         { action: "Show", run: () => store.run(["show", rs[0].name]) })
            onFailed: text => toast.show(text, { danger: true })
            onVisibleChanged: if (!visible) content.forceActiveFocus()
        }
        SettingsPanel {
            id: settingsPanel
            behind: content
            c: win.look
            store: store
            onClosed: content.forceActiveFocus()
        }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
