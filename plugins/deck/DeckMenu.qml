import QtQuick
import Quickshell
import qs

// Deck (Spotify): track, cover art, playhead, controls and like.
// DeckState.qml reads what plays and sends the commands.
Column {
    id: m
    width: parent ? parent.width : 300
    spacing: 12

    DeckState { id: deck }
    readonly property alias info: deck.info
    property bool outOpen: false       // output device list open
    signal close()
    function openDeck() {
        Quickshell.execDetached([Quickshell.env("HOME") + "/.local/bin/deck-window"])
        m.close()
    }

    function fmt(ms) {
        const s = Math.floor(ms / 1000)
        return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0")
    }

    MenuHeader { width: parent.width; title: "Music" }

    // --- Deck not running / nothing playing ---
    MenuNote {
        visible: m.info === null && (deck.alive || deck.waits !== "")
        text: deck.alive ? "Nothing playing" : deck.waits === "signin" ? "Deck waits for you to sign in to Spotify in the browser" : "Starting Deck…"
    }
    MenuButton {
        visible: !deck.alive || m.info === null
        gap: 10   // no divider above it: the room sets it apart
        icon: "music"
        label: deck.alive || deck.waits === "starting" ? "Open Deck" : deck.waits === "signin" ? "Sign in to Spotify" : "Start Deck"
        onClicked: { if (deck.waits === "signin") { deck.signIn(); m.close() } else m.openDeck() }
    }

    // --- Playing: cover + info ---
    Row {
        visible: m.info !== null
        width: parent.width
        spacing: 14
        Image {
            id: cover
            width: 84; height: 84
            sourceSize: Qt.size(168, 168)
            fillMode: Image.PreserveAspectCrop
            source: m.info && m.info.cover ? m.info.cover : ""
            visible: source !== "" && status === Image.Ready
        }
        Rectangle {          // placeholder when there's no cover art
            width: 84; height: 84; radius: 6
            visible: !cover.visible
            color: Theme.hover
            Text { anchors.centerIn: parent; text: Icons.g("music"); color: Theme.dim; font { family: Icons.family; pixelSize: 30 } }
        }
        Column {
            width: parent.width - 84 - 14
            anchors.verticalCenter: parent.verticalCenter
            spacing: 3
            Text {
                width: parent.width; elide: Text.ElideRight
                text: m.info ? m.info.title : ""
                color: Theme.accent
                font { family: Theme.font; pixelSize: Theme.size.lead; weight: Theme.weight.bold }
            }
            Text {
                width: parent.width; elide: Text.ElideRight
                text: m.info ? m.info.artist : ""
                color: Theme.text
                font { family: Theme.font; pixelSize: Theme.size.body }
            }
            Text {
                width: parent.width; elide: Text.ElideRight
                text: m.info ? m.info.album : ""
                color: Theme.dim
                font { family: Theme.font; pixelSize: Theme.size.small }
            }
        }
    }

    // Playhead: bar + times (Deck has no seeking, so display only)
    Column {
        visible: m.info !== null
        width: parent.width
        spacing: 5
        Rectangle {
            width: parent.width; height: 4; radius: 2
            color: Theme.border
            Rectangle {
                width: deck.duration > 0 ? parent.width * (deck.position / deck.duration) : 0
                height: parent.height; radius: 2
                color: Theme.accent
            }
        }
        Item {
            width: parent.width; height: 16
            Text { anchors.left: parent.left; text: m.fmt(deck.position); color: Theme.dim; font { family: Theme.font; pixelSize: Theme.size.caption } }
            Text { anchors.right: parent.right; text: m.fmt(deck.duration); color: Theme.dim; font { family: Theme.font; pixelSize: Theme.size.caption } }
        }
    }

    // Controls: previous, play/pause, next + like
    Item {
        visible: m.info !== null
        width: parent.width
        height: 44

        Row {
            anchors.centerIn: parent
            spacing: 26
            Repeater {
                model: [
                    { glyph: "skip-back", size: 22, act: "previous" },
                    { glyph: "play", size: 30, act: "toggle" },
                    { glyph: "skip-forward", size: 22, act: "next" }
                ]
                delegate: Text {
                    required property var modelData
                    anchors.verticalCenter: parent.verticalCenter
                    text: Icons.g(modelData.act === "toggle" ? (deck.playing ? "pause" : "play") : modelData.glyph)
                    color: area.containsMouse ? Theme.primary : Theme.text
                    font { family: Icons.family; pixelSize: modelData.size }
                    MouseArea {
                        cursorShape: Qt.PointingHandCursor
                        id: area
                        anchors { fill: parent; margins: -8 }
                        hoverEnabled: true
                        onClicked: modelData.act === "toggle" ? deck.togglePlay() : deck.ctl([modelData.act])
                    }
                }
            }
        }
        Text {
            id: outBtn
            anchors { left: parent.left; verticalCenter: parent.verticalCenter }
            text: Icons.g("speaker")
            color: m.outOpen ? Theme.primary : (outArea.containsMouse ? Theme.primary : Theme.dim)
            font { family: Icons.family; pixelSize: 22 }
            MouseArea { cursorShape: Qt.PointingHandCursor; id: outArea; anchors { fill: parent; margins: -8 } hoverEnabled: true; onClicked: m.outOpen = !m.outOpen }
        }
        Text {
            id: heart
            visible: deck.liked !== null && deck.liked !== undefined
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            text: Icons.g("heart")
            color: deck.liked ? Theme.primary : (heartArea.containsMouse ? Theme.primary : Theme.dim)
            font { family: Icons.family; pixelSize: 22 }
            MouseArea { cursorShape: Qt.PointingHandCursor; id: heartArea; anchors { fill: parent; margins: -8 } hoverEnabled: true; onClicked: deck.toggleLike() }
        }
    }

    // Output device (same list as in the Sound menu)
    OutputList { visible: m.info !== null && m.outOpen; active: visible; width: parent.width }

    // While playing: bring up Deck's window (or start it); when nothing is playing the same button is at the top
    MenuButton {
        visible: m.info !== null
        gap: 10
        icon: "music"
        label: "Open Deck"
        onClicked: m.openDeck()
    }
}
