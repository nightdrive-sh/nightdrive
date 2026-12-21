import QtQuick

// Dictation's card at the top centre (ToastStack), while Voxtype records or transcribes (DictationIndicator.qml), as it
// was before #3428: what you say is typed into your window. Never while Ask Claude is open: its field has a wave of its
// own, and a dictation to Ask Claude opens it (#5609).
// It never takes a key.
Toast {
    id: dt
    required property var ask                 // AskClaudeToast: its dictation and whether it listens for Claude

    shown: ask.dictation.shown && !ask.asking
    cardWidth: indicator.implicitWidth
    cardHeight: indicator.implicitHeight

    DictationIndicator {
        id: indicator
        dictation: dt.ask.dictation
        running: dt.shown
    }
}
