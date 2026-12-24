import QtQuick
import Quickshell
import qs
import qs.kit

// For you: say what you are into, and Claude suggests a few podcasts, each on a card with its newest episode to hear
// before subscribing (Suggest.qml asks). A row is a podcast: ⏎ opens its page, p plays that episode.
Item {
    id: root
    required property QtObject c
    required property var win
    required property Suggest from
    property int index: -1
    property bool active: false             // the keys are in the cards
    property real indent: 0
    signal picked(int i)
    readonly property alias field: field
    readonly property alias list: list
    // As they are now: subscribed to since, and how far its episode was heard, for e and its undo
    readonly property var rows: from.rows.map(p => Object.assign({}, p, { subscribed: win.store.podcasts.some(s => s.id === p.id),
        newest: Object.assign({}, p.newest, win.store.also[p.newest.id] || {}) }))
    readonly property var ideas: ["I like games", "Space, but calm", "A good mystery", "Something to fall asleep to"]
    function look() { from.ask(field.text) }
    function say(words) { field.text = words; look() }

    Rectangle {
        id: box
        x: root.indent
        width: Math.min(640, root.width - 2 * root.indent); height: 42
        radius: 10
        color: root.c.raised
        border.color: field.activeFocus ? root.c.primary : root.c.line
        AppSearchField {
            id: field
            anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 14
            c: root.c
            placeholder: "What are you into?"
            onEdited: if (!text.trim()) root.from.clear()
            onReturnPressed: root.look()
        }
    }
    Flow {
        visible: !root.from.said
        x: root.indent; anchors.top: box.bottom; anchors.topMargin: 16
        width: box.width
        spacing: 8
        Repeater {
            model: root.ideas
            delegate: AppButton {
                required property string modelData
                c: root.c; label: modelData
                onClicked: root.say(modelData)
            }
        }
    }
    AppEmpty {
        anchors.horizontalCenter: parent.horizontalCenter
        y: root.height * 0.3
        c: root.c
        danger: root.from.trouble !== ""
        visible: root.from.said !== "" && !root.rows.length
        title: root.from.asking ? "Claude looks for podcasts…" : root.from.trouble ? "No suggestions came" : "Nothing found for that"
        text: root.from.asking ? "It can take half a minute" : root.from.trouble || "Say it another way, or a little more"
    }
    ListView {
        id: list
        TouchScroll { view: list }
        x: root.indent
        width: box.width
        anchors { top: box.bottom; topMargin: 16; bottom: parent.bottom }
        clip: true
        spacing: 12
        bottomMargin: 20
        model: ScriptModel { values: root.rows; objectProp: "id" }
        currentIndex: root.index
        delegate: SuggestCard {
            required property var modelData
            required property int index
            width: list.width
            c: root.c; win: root.win
            podcast: modelData
            selected: root.index === index
            active: root.active
            onPicked: root.picked(index)
        }
    }
}
