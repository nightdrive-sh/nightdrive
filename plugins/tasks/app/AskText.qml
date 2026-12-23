import QtQuick
import qs.kit

// A title or a folder asked for: the kit's question, whose look came from here (#3885). open() as the old Ask's: its
// hint second, and an empty answer is no answer. Its answer is a button too (#3946): okLabel, Add unless the caller
// names another (Save)
AppPrompt {
    id: prompt
    buttons: true
    function open(title, hint, initial, then, ok) {
        okLabel = ok || "Add"
        prompt.ask(title, initial, text => { if (text) then(text) }, -1, hint)
    }
}
