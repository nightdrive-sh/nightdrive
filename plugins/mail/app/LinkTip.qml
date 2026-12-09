import QtQuick
import qs.kit

// The address of the link under the pointer, beside it, as a browser's status line shows it: a message's link may
// say one site and go to another (<a href="https://evil…">www.bank.fi</a> in an HTML message, which shows only its
// words), so where it goes is seen before it is followed (#4712). Put it in the TextEdit (view), with its
// HoverHandler (pointer).
Tip {
    id: tip
    required property TextEdit view
    required property HoverHandler pointer
    text: view.hoveredLink
    hovered: view.hoveredLink !== ""
    maxWidth: 520
    // Placed a moment after the link changes: TextEdit's hoveredLink changes before the HoverHandler has the
    // pointer's new place (AppText's link tip does the same)
    Connections { target: tip.view; function onHoveredLinkChanged() { Qt.callLater(tip.follow) } }
    function follow() {
        const p = pointer.point.position
        x = p.x
        y = p.y + 22
        if (shown) place()
    }
}
