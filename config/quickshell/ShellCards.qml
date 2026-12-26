import QtQuick
import Quickshell

// The cards that come up by themselves or by a key: Ask Claude's, and the toasts under the bar. shell.qml makes them after
// the bar's first frame (#6051); what came meanwhile isn't lost: an alarm's and a held request's card ask the signal bus
// for it as they connect, and a reminder with no banner to show it comes as a pinned notification.
// `shell` is shell.qml's root, null for the moment between this being made and given it.
Scope {
    id: root
    property var shell: null
    function closeAsk() { askToast.close() }

    // Ask Claude at the bottom centre of the focused screen, on a surface of its own (AskClaudeStack.qml, #5486)
    AskClaudeStack {
        AskClaudeToast {
            id: askToast
            // a password prompt or Claude's long card goes over it and takes the keys (a short card comes into it)
            stepAside: !!root.shell && root.shell.covered
            // Both would want the keyboard, so the launcher closes, but only once the toast is on screen (drawn): closing
            // it first left a frame or two with neither, a flash (#1895).
            // handOff closes it anyway if that frame doesn't come (the toast stepped aside for a password prompt).
            onAskingChanged: if (asking && root.shell && root.shell.launcherOpen) handOff.restart()
            onDrawn: if (handOff.running) { handOff.stop(); root.shell.closeLauncher() }
        }
    }
    Timer { id: handOff; interval: 250; onTriggered: root.shell.closeLauncher() }

    // Toasts below the bar (ToastStack.qml), stacked in this order. These on the main screen (#3741), as the
    // notifications; the dictation's card and cleaning mode's countdown below on the focused one, where you type or clean
    ToastStack {
        onMain: true
        AlarmCard {}    // an alarm on the signal bus, until acknowledged (config/signals/alarms.py)
        Osd {}
        RemindToast {}  // a quick reminder that came due (hypr/scripts/remind, launcher › Tools › Remind)
        HoldCard {}     // Sleep, Lock, Shut down… held by a rule on the signal bus (config/signals/holds.py)
    }
    ToastStack {
        DictationToast { ask: askToast }   // the dictation's card (or the sessions bar's button, for Claude)
        CleanToast {}   // cleaning mode's countdown (hypr/scripts/clean-input)
    }
}
