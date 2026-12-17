import QtQuick
import qs
import qs.kit

// The message's own buttons, as its sender named them: open a file or folder, an address, a session, a task, run a
// command, or try or land a task run's change (#3971: TaskButtons does those; a landed one shows it, greyed, as done).
// A run button shows its whole command while the pointer is on it, in a monospaced card under it laid over what follows
// (nothing moves), and a click on it only asks (RunPanel), where the command and its folder are shown again in full: it
// never runs from here. The others do what they say at once (press).
Flow {
    id: root
    required property QtObject c
    property var actions: []             // Store.message.actions (a run one with its line: cli.py's full())
    property string elsewhere: ""        // the computer it was left on, when not this one (#3513): its own buttons work there
    readonly property var local: ["open", "run", "session", "try", "land"]     // press.py's LOCAL
    function away(a) { return elsewhere !== "" && local.indexOf(a.kind) >= 0 }
    signal press(int index)
    signal ask(int index)                // a run button: its card first; try and land: TaskButtons
    spacing: 10
    z: 3                                 // a command's card over the text under the buttons
    readonly property var glyphs: ({ open: "folder-open", url: "external-link", run: "square-terminal",
                                     session: "bot", task: "list-checks", try: "flask-conical", land: "git-merge" })
    // A try or land button's task as show read it (task_buttons.py): ready, landed, nothing, or error with its reason
    function stateOf(a) { return a.state ? a.state.state : "" }
    function landed(a) { return (a.kind === "land" || a.kind === "try") && stateOf(a) === "landed" }
    function tipOf(a) {
        return away(a) ? "Works on " + elsewhere + ", where it was left"
            : a.kind === "open" ? a.path : a.kind === "url" ? a.url : a.kind === "session" ? "Go to the session"
            : a.kind === "task" ? "Open task #" + a.task
            : landed(a) ? "#" + a.task + " has landed in " + a.state.base + (a.state.landed.length ? " (" + a.state.landed[0] + ")" : "")
            : stateOf(a) === "error" ? a.state.reason
            : a.kind === "try" ? "Try #" + a.task + "'s change from its worktree, beside what runs now"
            : a.kind === "land" && stateOf(a) === "nothing" ? "#" + a.task + "'s branch has nothing to land"
            : a.kind === "land" ? "Land #" + a.task + "'s branch" + (a.state && a.state.base ? " in " + a.state.base : "")
                                  + ": its commits are shown first" : ""
    }

    Repeater {
        model: root.actions
        delegate: AppButton {
            id: button
            required property var modelData
            required property int index
            readonly property bool run: modelData.kind === "run"
            // Asked first, or TaskButtons' (Try may ask which, Land shows its commits)
            readonly property bool asks: run || modelData.kind === "try" || modelData.kind === "land"
            readonly property bool landed: root.landed(modelData)
            z: hovered ? 1 : 0
            c: root.c; glyph: landed && modelData.kind === "land" ? "check" : root.glyphs[modelData.kind] || "circle"
            label: landed && modelData.kind === "land" ? "Landed in " + modelData.state.base : modelData.label
            // Done, or not doable: greyed but not disabled, so its tip says why and a click only says so (TaskButtons)
            opacity: landed || root.away(modelData) || root.stateOf(modelData) === "error"
                     || modelData.kind === "land" && root.stateOf(modelData) === "nothing" ? 0.5 : 1
            tip: root.tipOf(modelData); tipAlign: "left"
            keys: index < 8 ? "⌥" + (index + 1) : ""      // shell.qml presses the first eight from the keyboard
            // Away: no card first, the press itself says where it works (a toast)
            onClicked: asks && !root.away(modelData) ? root.ask(index) : root.press(index)

            // The command, from the button's left edge, as wide as the buttons' row at most (a long one wraps)
            Rectangle {
                visible: button.run && button.hovered && !root.away(button.modelData)
                x: 0; y: button.height + 6
                width: Math.min(line.implicitWidth + 20, root.width - button.x)
                height: line.implicitHeight + 12
                radius: 6
                color: root.c.solid
                border.width: 1; border.color: root.c.divider
                Text {
                    id: line
                    x: 10; y: 6
                    width: Math.min(implicitWidth, root.width - button.x - 20)
                    wrapMode: Text.WrapAnywhere
                    textFormat: Text.PlainText
                    text: button.run ? "Run: " + button.modelData.line : ""
                    font.family: root.c.mono; font.pixelSize: Theme.size.caption
                    color: root.c.text
                }
            }
        }
    }
}
