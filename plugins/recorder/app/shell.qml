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
// RecordingActions renames, exports, shows and trashes it (or the ones RecordingMarks marked); TranscriptView, in the view, transcribes it. This file holds the window together: the layout, what the keys
// do (kit/AppKeys; their sheet: KeyHelp.qml) and the IPC the recorder command calls when something changed elsewhere.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Recorder"
        implicitWidth: size.tallW
        implicitHeight: size.tallH
        color: c.bg
        onClosed: quit()
        // The user's own close, over a recording that goes on: the next start is on the newest recording
        function quit() { recorderKeep.close(); Qt.quit() }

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
        function closeView() { if (!viewOpen) return keys.pass; viewOpen = false }
        // Tab while recording: the recordings, or back to the strip
        function turn() { if (store.idle) return keys.pass; expanded = !expanded }
        // The panel needs the tall window: from a paused strip, the recordings show (as l) first
        function pickMic() { if (store.recording) return; if (strip) expanded = true; mics.open() }

        IpcHandler {
            target: "recorder"
            function refresh(): void { store.refresh() }
            function openSettings(): void { settingsPanel.open() }   // the kit's `recorder settings`
        }

        ColumnLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            focus: true

            // The shared keys (kit/AppKeys). There is no sidebar, so nothing for them to go back to but the list from a
            // recording's page. The strip shows no recordings: there only its own keys do something, and n
            AppKeys {
                id: keys
                app: "recorder"
                c: win.look
                sheet: sheet; list: content; view: recordingList
                rows: win.strip ? [] : store.recordings; index: store.index
                onPicked: i => store.pickAt(i)
                marks: !win.strip
                marking: ({ count: marks.count, rows: () => marks.recs, toggle: i => marks.toggleAt(i),
                            set: (i, on) => marks.set(store.recordings[i], on), all: () => marks.all(), clear: () => marks.clear() })
                does: Object.assign({
                    quit: () => win.quit(),
                    "new": () => store.newOne(),
                    // The toast's Undo (a rename, a trash), and only an Undo: an export's toast offers Show, which ⌘Z mustn't run
                    undo: () => { if (toast.action === "Undo") toast.act() },
                    settings: () => settingsPanel.open()
                }, win.strip ? {} : {
                    open: () => win.open(),
                    back: () => win.closeView(),
                    close: () => win.closeView(),
                    rename: () => actions.rename(),
                    "delete": recs => actions.trashAll(recs)
                })
                own: Object.assign({
                    // Held, Space would start and pause by turns
                    Space: e => { if (!e.isAutoRepeat) store.toggle() },
                    "⏎": () => store.idle ? pass : store.save(),
                    m: () => win.pickMic(),
                    Tab: () => win.turn(), "⇧Tab": () => win.turn()
                }, win.strip ? {} : {
                    p: () => player.toggle(),
                    "←": () => player.skip(-player.step), "→": () => player.skip(player.step),
                    "⇧J": () => act("select", "⇧↓"), "⇧K": () => act("select", "⇧↑"),
                    e: () => { if (marks.count) actions.exportAll(marks.recs); else actions.exportIt() },
                    o: () => actions.show(),
                    t: () => view.transcribe()
                })
                ownRepeats: ["⇧J", "⇧K"]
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
        // Two fingers to the right, and the mouse's back button: as the arrow in the header (#6210)
        AppMouseNav { enabled: content.enabled; canBack: win.onePane && win.viewOpen; onBack: if (canBack) win.viewOpen = false }
    }

    // Where it is, over a restart, an update and a crash (#5906)
    RecorderKeep { id: recorderKeep; win: win; store: store; player: player; list: recordingList; transcript: view.transcript }
    // `recorder restart` (kit/app.sh) asks this first: the place is written, and comes back whole
    IpcHandler { target: "leave"; function quit(): void { recorderKeep.leave(); Qt.quit() } }
    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
