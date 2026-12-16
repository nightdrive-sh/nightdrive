import QtQuick

// The top bar's dot: something waits for you (unread in Inbox, a reminder not yet Done, things from the phone in Ferry,
// a Claude session asking). Drawn over the top right corner of `on` (an icon), so showing it never changes the icon's
// width and the row of icons beside it stays put (#5281); a count, where there is one, is in the module's menu.
// One place for its size, colour and position: every bar icon with a dot uses this (BarModule's status "dot").
Rectangle {
    required property Item on     // the icon it sits on (a sibling, in the same parent)
    property real dpr: 1
    function snap(v) { return Math.round(v * dpr) / dpr }
    width: 7; height: 7; radius: 3.5
    x: snap(on.x + on.width - 3); y: snap(on.y - 1)   // off the icon's corner, clear of the bot's head (#3720)
    color: Theme.danger   // red like a critical module; no ring around it: the bar's background can be see-through
}
