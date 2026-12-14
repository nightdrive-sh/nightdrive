import QtQuick

// Which of the window's three parts show (#5135): the tree, the text and the story's Claude. Wide, all three do, as the
// user has them (⌘\, ⌘J). Up to claudeRoom the tree and Claude take turns beside the text, and below onePaneMax all
// three do, as in Notes and Home. A turn follows the keys: the part they go to shows, so no key acts on a tree that
// gave way (Del would trash a file out of sight).
QtObject {
    id: root
    required property real width
    property bool can: false            // there is a Claude
    property bool treeWanted: true      // ⌘\ hides the tree for writing alone
    property bool claudeWanted: true    // ⌘J's, kept in the story's prefs
    readonly property int onePaneMax: 620
    readonly property int claudeRoom: 860
    readonly property bool onePane: width < onePaneMax
    property string at: "tree"          // tree, text or claude: where the keys are, or were last
    property string side: "tree"        // the one of the tree and Claude they were in last: beside the text in a narrow window
    property string from: "tree"        // where they came to Claude from: one pane goes back there

    readonly property bool narrow: width <= claudeRoom
    // Hidden with ⌘\ it still comes while the keys are in it (Esc in the text), and goes with them
    readonly property bool treeAsked: treeWanted || narrow && at === "tree"
    readonly property bool turns: narrow && can && claudeWanted && treeAsked
    readonly property bool claude: can && (onePane ? at === "claude" : claudeWanted && (!turns || side === "claude"))
    readonly property bool text: !onePane || at === "text"
    readonly property bool tree: onePane ? !text && !claude : treeAsked && !(turns && side === "claude")

    function go(where) {
        if (where === at) return
        if (where === "claude") from = at
        at = where
        if (where !== "text") side = where
    }
}
