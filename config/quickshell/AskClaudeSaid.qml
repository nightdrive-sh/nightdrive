import QtQuick

// A message's text in Ask Claude's conversation (AskClaudeThread), selectable with the mouse (#1904). Read-only TextEdit
// rather than Text, for the selection. activeFocusOnPress off: a click must not take the keys from the field (Enter
// would no longer send); persistentSelection keeps the selection drawn without focus. Selecting in one clears the
// thread's other selection, so there is one to copy (thread.selection). A click (not a drag) is the thread's too
// (tapped): the TextEdit takes the press, so a handler on the thread itself never sees it.
TextEdit {
    id: said
    required property Item thread
    wrapMode: TextEdit.Wrap
    textFormat: TextEdit.PlainText
    readOnly: true
    selectByMouse: true
    activeFocusOnPress: false
    persistentSelection: true
    selectionColor: Theme.sel
    selectedTextColor: color
    color: Theme.text
    font { family: Theme.font; pixelSize: thread.fontSize; weight: thread.fontWeight }
    onSelectedTextChanged: {
        if (selectedText === "") { if (thread.selection === said) thread.selection = null; return }
        if (thread.selection && thread.selection !== said) thread.selection.deselect()
        thread.selection = said
    }
    TapHandler { onTapped: said.thread.tapped() }
}
