import QtQuick

// Title, an optional subtitle on the right (smaller, dimmed: e.g. the Claude plan), an optional on/off toggle on the right edge,
// and an optional small button left of it (`action: "Clear"`, `onActionClicked`), dimmed while `actionEnabled` is false.
// `tool`: an icon button at the right edge, after the small button, with `toolLabel` beside the icon if set (Ferry's
// Settings: `onToolClicked`).
Item {
    id: h
    property string title: ""
    property string subtitle: ""
    property bool showToggle: false
    property bool checked: false
    signal toggled()
    property string action: ""
    property bool actionEnabled: true
    signal actionClicked()
    property string tool: ""
    property string toolLabel: ""
    signal toolClicked()
    // What the parts on the right take, from the edge in: the toggle, then the tool
    readonly property int edgeRoom: (showToggle ? 44 : 0) + (tool !== "" ? toolButton.width + 8 : 0)
    property bool navSelected: false   // selected during keyboard navigation
    readonly property bool navEnabled: showToggle || (action !== "" && actionEnabled)
    function navActivate() { if (showToggle) toggled(); else if (action !== "" && actionEnabled) actionClicked() }
    // apart: a header further down a menu (Sound's Microphone, Headphones' Equalizer): a section title with a toggle. Its
    // title is a MenuSection's size, so only the menu's own header is large, and it gets some room above it in place of
    // a divider (less than MenuSection's apart: the rows above it already end in their own padding)
    property bool apart: false
    readonly property int lead: apart ? 8 : 0
    // What the right side takes, so a long title (a printer's or device's full name, #4139) ends in … before it
    // instead of running under the subtitle and past the menu's edge
    readonly property real rightRoom: edgeRoom + (action !== "" ? actionPill.width + 10 : 0)
        + (subtitle !== "" ? subtitleText.implicitWidth : 0)
        + (subtitle !== "" || action !== "" || edgeRoom > 0 ? 12 : 0)

    height: 26 + lead
    Text {
        id: titleText
        anchors { left: parent.left; verticalCenter: parent.verticalCenter; verticalCenterOffset: h.lead / 2 }
        width: h.width > 0 ? Math.min(implicitWidth, Math.max(0, h.width - h.rightRoom)) : implicitWidth
        elide: Text.ElideRight
        text: h.title.toUpperCase()
        textFormat: Text.PlainText   // a title may be a device's name: never markup
        color: Theme.primary
        // Demibold (#3977), as the launcher's and the apps' section titles: medium and regular read thin in Inter
        font { family: Theme.font; pixelSize: h.apart ? Theme.size.caption : Theme.size.small; weight: Theme.weight.demibold; letterSpacing: 0.6 }
    }
    Text {
        id: subtitleText
        visible: h.subtitle !== ""
        anchors { right: h.action !== "" ? actionPill.left : parent.right; rightMargin: h.action !== "" ? 10 : h.edgeRoom
                  baseline: titleText.baseline }
        text: h.subtitle.toUpperCase()
        textFormat: Text.PlainText
        color: Theme.dim
        font { family: Theme.font; pixelSize: Theme.px(10); letterSpacing: 0.6 }
    }
    MenuPill {
        id: actionPill
        visible: h.action !== ""
        anchors { right: parent.right; rightMargin: h.edgeRoom; verticalCenter: parent.verticalCenter; verticalCenterOffset: h.lead / 2 }
        label: h.action
        usable: h.actionEnabled
        navEnabled: false   // the header's own stop presses it
        on: h.navSelected && !h.showToggle
        onClicked: h.actionClicked()
    }
    // The tool: its own keyboard stop (shell.qml's navRows finds it)
    MenuPill {
        id: toolButton
        visible: h.tool !== ""
        anchors { right: parent.right; rightMargin: h.showToggle ? 44 : 0; verticalCenter: parent.verticalCenter; verticalCenterOffset: h.lead / 2 }
        icon: h.tool
        label: h.toolLabel
        onClicked: h.toolClicked()
    }
    Toggle {
        visible: h.showToggle
        anchors { right: parent.right; verticalCenter: parent.verticalCenter; verticalCenterOffset: h.lead / 2 }
        checked: h.checked
        navSelected: h.navSelected
        onToggled: h.toggled()
    }
}
