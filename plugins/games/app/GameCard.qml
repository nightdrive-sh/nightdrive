import QtQuick
import qs
import qs.kit

// One game in the grid: its cover (GameCover.qml), the name under it, and while Steam downloads it, how far. A game you own in Steam
// but haven't installed (Library, #4453) says so under its name, its cover as bright as any: Library is nearly all such
// games, and dimmed they made the whole view look faded (Jari, 6.12.). The picked one has
// a frame in the theme's colour and lifts a little, as a console's home screen does.
Item {
    id: card
    required property QtObject c
    required property var game
    property bool current: false
    property bool tv: false
    property int coverWidth: 180
    readonly property bool owned: game.state === "library"    // in Steam's library, not installed
    signal clicked()
    signal doubleClicked()

    width: coverWidth
    height: coverWidth * 1.5 + 54

    GameCover {
        id: cover
        width: card.coverWidth
        height: card.coverWidth * 1.5
        c: card.c
        game: card.game
        scale: card.current ? 1.04 : 1
        Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: card.clicked()
            onDoubleClicked: card.doubleClicked()
        }
        // The controller's mode: the button that opens its page, as LB, RB and Y stand by what they turn
        KeyCap {
            visible: card.tv && card.current
            anchors { right: parent.right; top: parent.top; margins: Math.round(card.coverWidth / 17) }
            c: card.c; keys: "X"; capSize: Math.round(card.coverWidth / 7); tint: card.c.title; ground: card.c.solid
        }
    }
    // The picked one's frame, around the card (outside its clip), lifted with it
    Rectangle {
        anchors.fill: cover
        anchors.margins: -5
        scale: cover.scale
        radius: cover.radius + 5
        color: "transparent"
        border.width: 3
        border.color: card.current ? card.c.primary : "transparent"
    }
    Text {
        anchors { top: cover.bottom; topMargin: 12; left: parent.left; right: parent.right }
        text: card.game.name
        textFormat: Text.PlainText
        color: card.current ? card.c.title : card.c.text
        font { family: card.c.font; pixelSize: Theme.px(card.coverWidth / 12); weight: card.current ? Theme.weight.demibold : Theme.weight.normal }
        elide: Text.ElideRight
        horizontalAlignment: Text.AlignHCenter
    }
    // Where it is from, and what `games check` found of it on this computer (#5924); a failure's reason under the picked one
    Row {
        id: foot
        anchors { top: cover.bottom; topMargin: 12 + Math.round(card.coverWidth / 12) + 8; horizontalCenter: parent.horizontalCenter }
        spacing: 7
        readonly property var check: card.game.check || null
        readonly property bool shown: check !== null && card.game.installed && !card.game.running
        Text {
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, card.width - (result.shown ? result.width + foot.spacing : 0))
            text: card.owned ? "Not installed" : !card.game.installed ? "Downloading " + card.game.progress + " %" : card.game.running ? "Running"
                  : foot.shown && card.current && foot.check.why ? foot.check.why
                  : card.game.source === "steam" ? "Steam" : ""
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: card.game.installed && card.game.running ? card.c.primary : card.c.dim   // running: A switches to it
            font { family: card.c.font; pixelSize: Theme.px(card.coverWidth / 15) }
        }
        AppBadge {
            id: result
            anchors.verticalCenter: parent.verticalCenter
            c: card.c
            text: foot.shown ? foot.check.label : ""
            tint: !foot.check || foot.check.result === "plays" ? card.c.primary : foot.check.result === "fails" ? card.c.danger : card.c.warning
            pixelSize: Theme.px(card.coverWidth / 17)
        }
    }
}
