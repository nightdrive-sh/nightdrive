import QtQuick

// Which of the window's parts show (#5147): the sidebar, the conversation and who is here. Wide, all three, as the user
// has them (w and the panel's ✕ keep the choice). Narrower than wideMin, who is here comes only when asked, in the
// sidebar's place, and goes as the keys go back to the sidebar; below onePaneMax one part shows at a time, as in
// Notes, Home and Story. A turn follows the keys: the part they go to shows, so no key
// acts on a list out of sight.
QtObject {
    id: root
    required property real width
    property bool peopleWanted: true    // wide: the panel's ✕ and w close it, and the choice stays
    property bool channel: false        // the conversation open is a channel: only a channel has people to show
    readonly property int onePaneMax: 620
    readonly property int wideMin: 1000
    readonly property bool onePane: width < onePaneMax
    readonly property bool wide: width >= wideMin
    property string at: "side"          // side, main or people: where the keys are, or were last

    readonly property bool people: channel && (wide ? peopleWanted : at === "people")
    readonly property bool main: onePane ? at === "main" : true
    readonly property bool side: onePane ? at === "side" : wide || at !== "people"

    function go(where) { at = where }
}
