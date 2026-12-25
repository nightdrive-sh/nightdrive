import QtQuick
import qs
import qs.kit

// The picked game's page (#5940), over the covers in their place: its cover, what is known of it, and what can be done with it as
// rows, so a controller does it all: ↑ ↓ pick a row, A does it, ← → go to the game before and after, B goes back. The
// window has the keys and hands them here (move, act). The rows a game has are its own: `rows` grows as Games learns more
// to do with one (a game's own settings, #5921). In the controller's mode the buttons stand under the rows.
Item {
    id: page
    required property QtObject c
    property var game: null
    property real k: 1
    property bool tv: false
    property bool busy: false            // a game is being started: one start at a time
    signal play()
    signal properties()
    signal back()
    signal beside(int step)

    // The window sets it back to the first with another game (openPage, beside), never a change of `game`: a new list
    // (every 5 s while Steam downloads) goes by the first game for a moment, and the row picked must hold
    property int row: 0
    readonly property int at: Math.min(row, rows.length - 1)
    readonly property var rows: {
        if (!game) return []
        const out = [{ id: "play", glyph: game.state === "library" ? "download" : "play",
                       label: game.running ? "Switch to it" : game.state === "library" ? "Install"
                            : game.state === "downloading" ? "Show the download in Steam" : "Play" }]
        if (game.source === "steam" && game.state !== "library")
            out.push({ id: "properties", glyph: "settings", label: "Settings in Steam" })
        return out
    }
    function move(dir) {
        if (dir === "up") row = Math.max(0, at - 1)
        else if (dir === "down") row = Math.min(rows.length - 1, at + 1)
        else beside(dir === "left" ? -1 : 1)
    }
    function act(i) {
        const r = rows[i === undefined ? at : i]
        if (!r || busy) return
        if (r.id === "play") play()
        else properties()
    }

    function size(bytes) {
        const gb = bytes / 1e9
        return gb >= 10 ? Math.round(gb) + " GB" : gb >= 1 ? gb.toFixed(1) + " GB" : Math.max(1, Math.round(bytes / 1e6)) + " MB"
    }
    readonly property string facts: {
        if (!game) return ""
        const out = [game.source === "steam" ? "Steam" : "App"]
        if (game.state === "library") out.push("not installed")
        else if (game.state === "downloading") out.push("downloading " + game.progress + " %")
        else if (game.running) out.push("running")
        if (game.size) out.push(size(game.size))
        if (game.played) out.push("last played " + Regional.relative(new Date(game.played * 1000)).replace(/^Yesterday$/, "yesterday"))
        return out.join("  ·  ")
    }

    Row {
        id: body
        anchors.centerIn: parent
        spacing: Math.round(48 * page.k)
        GameCover {
            id: cover
            c: page.c
            game: page.game || ({})
            width: Math.round(Math.min(260 * page.k, page.width * 0.3))
            height: width * 1.5
        }
        Column {
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(Math.round(480 * page.k), page.width - cover.width - body.spacing - 2 * Math.round(36 * page.k))
            spacing: Math.round(10 * page.k)
            Text {
                width: parent.width
                text: page.game ? page.game.name : ""
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                maximumLineCount: 3
                elide: Text.ElideRight
                color: page.c.title
                font { family: page.c.font; pixelSize: Theme.px(30 * page.k); weight: Theme.weight.demibold }
            }
            Text {
                width: parent.width
                text: page.facts
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                color: page.c.dim
                font { family: page.c.font; pixelSize: Theme.px(14 * page.k) }
            }
            // What `games check` found of it on this computer
            Text {
                readonly property var check: page.game && page.game.installed ? page.game.check || null : null
                width: parent.width
                visible: check !== null
                text: check ? check.text + " (checked on this computer)" : ""
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                color: check && check.result === "fails" ? page.c.danger : page.c.dim
                font { family: page.c.font; pixelSize: Theme.px(14 * page.k) }
            }
            Item { width: 1; height: Math.round(10 * page.k) }
            Repeater {
                model: page.rows
                Rectangle {
                    id: line
                    required property var modelData
                    required property int index
                    readonly property bool picked: index === page.at
                    width: parent.width
                    height: Math.round(48 * page.k)
                    radius: Math.round(10 * page.k)
                    color: picked ? page.c.primary : hover.hovered ? Qt.lighter(page.c.solid, 1.5) : Qt.lighter(page.c.solid, 1.25)
                    readonly property color ink: picked ? page.c.bg : page.c.text
                    Row {
                        anchors { left: parent.left; leftMargin: Math.round(16 * page.k); verticalCenter: parent.verticalCenter }
                        spacing: Math.round(12 * page.k)
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: Icons.g(line.modelData.glyph)
                            color: line.ink
                            font { family: Icons.familyLight; pixelSize: Math.round(18 * page.k) }
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: line.modelData.label
                            color: line.ink
                            font { family: page.c.font; pixelSize: Theme.px(15 * page.k); weight: line.picked ? Theme.weight.demibold : Theme.weight.normal }
                        }
                    }
                    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: { page.row = line.index; page.act(line.index) } }
                }
            }
            Row {
                topPadding: Math.round(10 * page.k)
                spacing: Math.round(8 * page.k)
                KeyCap {
                    anchors.verticalCenter: words.verticalCenter
                    c: page.c; keys: page.tv ? "B" : "Esc"; capSize: Math.round(22 * page.k)
                }
                Text {
                    id: words
                    text: "All games"
                    color: page.c.dim
                    font { family: page.c.font; pixelSize: Theme.px(13 * page.k) }
                    TapHandler { onTapped: page.back() }
                }
            }
        }
    }
}
