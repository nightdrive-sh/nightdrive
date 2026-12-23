import QtQuick
import qs

// Tailscale's copy button at a machine's row's right edge (MenuRowButton; the row's `reserve` keeps the IP beside it). A
// click copies the IP without opening the row; a check takes the icon's place for a moment.
MenuRowButton {
    id: b
    required property var menu      // TailscaleMenu: copy(), copied, mouseOk()
    required property string ip
    readonly property bool copied: menu.copied === ip
    navEnabled: visible && ip !== ""
    function navActivate() { menu.copy(ip) }   // a key has no second press to guard against, as mouseOk() does
    icon: copied ? "check" : "copy"
    iconColor: copied ? Theme.accent : lit ? Theme.text : Theme.dim
    onClicked: if (menu.mouseOk()) menu.copy(ip)
}
