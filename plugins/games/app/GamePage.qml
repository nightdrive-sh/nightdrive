import QtQuick
import qs
import qs.kit

// The picked game's page (#5940), over the covers in their place: its cover, what is known of it, and what can be done with it as
// rows, so a controller does it all: ↑ ↓ pick a row, A does it, ← → go to the game before and after, B goes back. The
// window has the keys and hands them here (move, act, back, pad). In the controller's mode the buttons stand under the rows.
// A game of Steam's has its settings there too (#6044; GameSettings.qml reads and writes them): Proton and the FPS cap open
// their choices in the rows' place, MangoHud is a switch, and the launch options are written over the page (GameKeys.qml).
Item {
    id: page
    required property QtObject c
    required property GameSettings settings
    property var game: null
    property real k: 1
    property bool tv: false
    property bool busy: false            // a game is being started: one start at a time
    signal play()
    signal properties()
    signal back()
    signal beside(int step)
    signal said(string text, bool danger)
    signal written()                     // the launch options' line is closed: the keys go back to the window

    // The row picked, by its name: a game's settings come a moment after its page, and a new list (every 5 s while Steam
    // downloads) goes by the first game for a moment. Back to the first with another game
    property string on: "play"
    property string inside: ""           // proton or fps while its choices show
    property bool armed: false           // the way back to Steam's defaults waits for its second press
    readonly property bool typing: line.visible
    readonly property int at: Math.max(0, rows.findIndex(r => r.id === on))
    // Only this game's: `game` goes by another for a moment as the list changes, and the settings change a little after it
    readonly property var now: game && settings.now && settings.now.id === game.id ? settings.now : null
    Connections {
        target: page.settings
        function onGameIdChanged() { page.inside = ""; page.armed = false; line.visible = false }
    }
    function first() { on = "play"; inside = ""; armed = false; line.visible = false }

    function fps(n) { return n ? n + " FPS" : "No cap" }
    readonly property var rows: {
        if (!game) return []
        if (now && inside === "proton")
            return now.proton.choices.map(p => ({ id: "proton:" + p.id, label: p.label, glyph: p.id === now.proton.value ? "check" : "", set: "proton=" + (p.id || "default") }))
        if (now && inside === "fps")
            return now.fps.choices.map(n => ({ id: "fps:" + n, label: fps(n), glyph: n === now.fps.value ? "check" : "", set: "fps=" + (n || "off") }))
        const out = [{ id: "play", glyph: game.state === "library" ? "download" : "play",
                       label: game.running ? "Switch to it" : game.state === "library" ? "Install"
                            : game.state === "downloading" ? "Show the download in Steam" : "Play" }]
        if (now) {
            const hud = now.mangohud
            out.push({ id: "proton", glyph: "layers", label: "Proton", value: (now.proton.choices.find(p => p.id === now.proton.value) || {}).label })
            out.push({ id: "fps", glyph: "gauge", label: "FPS cap", off: !now.fps.available && !now.fps.value,
                       value: now.fps.available || now.fps.value ? fps(now.fps.value) : "Needs MangoHud" })
            if (hud.available !== "no" || hud.value)
                out.push({ id: "mangohud", glyph: "activity", label: "MangoHud", off: hud.available !== "yes" && !hud.value,
                           value: hud.value ? "On" : hud.available === "missing" ? "Not installed" : "Off" })
            out.push({ id: "options", glyph: "terminal", label: "Launch options", value: now.options || "None" })
        }
        if (game.source === "steam" && game.state !== "library")
            out.push({ id: "properties", glyph: "settings", label: "Settings in Steam" })
        if (now && !now.default)
            out.push({ id: "reset", glyph: "rotate-ccw", label: armed ? "Again: Proton and launch options go" : "Back to Steam's defaults" })
        return out
    }
    function move(dir) {
        armed = false
        if (dir === "up") on = rows[Math.max(0, at - 1)].id
        else if (dir === "down") on = rows[Math.min(rows.length - 1, at + 1)].id
        else if (!inside) beside(dir === "left" ? -1 : 1)
    }
    // Back out of the choices; false when there was nothing to leave but the page
    function leave() {
        armed = false
        if (!inside) return false
        on = inside
        inside = ""
        return true
    }
    // The controller's buttons while the launch options are written
    function pad(button) { line.pad(button) }
    function enter(what) {
        const now = page.now[what]
        inside = what
        on = what + ":" + now.value
    }
    function act(i) {
        const r = rows[i === undefined ? at : i]
        if (!r || busy) return
        on = r.id
        if (r.id !== "reset") armed = false
        if (r.id === "play") play()
        else if (r.id === "properties") properties()
        else if (settings.busy) return
        else if (r.set) { leave(); settings.set([r.set]) }
        else if (r.off) said(r.id === "fps" ? "A Linux game's FPS cap needs MangoHud" + (now.mangohud.install ? ": " + now.mangohud.install : ", which doesn't work on this computer")
                                            : "MangoHud isn't installed. In a terminal: " + now.mangohud.install, false)
        else if (r.id === "proton" || r.id === "fps") enter(r.id)
        else if (r.id === "mangohud") settings.set(["mangohud=" + (now.mangohud.value ? "off" : "on")])
        else if (r.id === "options") { line.visible = true; line.open(now.options) }
        else if (!armed) armed = true
        else { armed = false; on = "properties"; settings.set(["reset"]) }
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
        visible: !page.typing
        anchors.centerIn: parent
        spacing: Math.round(48 * page.k)
        GameCover {
            id: cover
            visible: page.width >= 560       // a narrow window's room goes to the rows, whose values it cut
            c: page.c
            game: page.game || ({})
            width: Math.round(Math.min(260 * page.k, page.width * 0.3))
            height: width * 1.5
        }
        Column {
            id: side
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(Math.round(480 * page.k), page.width - (cover.visible ? cover.width + body.spacing : 0) - 2 * Math.round(36 * page.k))
            spacing: Math.round(8 * page.k)
            Column {
                id: head
                width: parent.width
                spacing: side.spacing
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
                Text {
                    width: parent.width
                    visible: text !== ""
                    text: page.settings.problem ? "Its settings: " + page.settings.problem
                        : page.now && page.inside === "proton" && page.now.proton.linux ? "Made for Linux: with a Proton picked, Steam downloads its Windows version"
                        : page.now && page.now.waiting && page.now.steam_runs ? "Steam restarts for the new settings when you press Play" : ""
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    color: page.settings.problem ? page.c.danger : page.c.dim
                    font { family: page.c.font; pixelSize: Theme.px(14 * page.k) }
                }
                Item { width: 1; height: Math.round(6 * page.k) }
            }
            // As high as its rows, scrolled where the window or the list of Protons leaves less room
            ListView {
                id: list
                width: parent.width
                height: Math.min(contentHeight, Math.max(Math.round(100 * page.k), page.height - head.height - foot.height - 2 * side.spacing - Math.round(24 * page.k)))
                spacing: Math.round(8 * page.k)
                clip: contentHeight > height
                boundsBehavior: Flickable.StopAtBounds
                model: page.rows
                currentIndex: page.at
                onCountChanged: positionViewAtIndex(page.at, ListView.Contain)
                onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
                delegate: GameRow {
                    required property var modelData
                    required property int index
                    width: list.width
                    c: page.c; k: page.k
                    row: modelData
                    picked: index === page.at
                    onPressed: page.act(index)
                }
            }
            Row {
                id: foot
                topPadding: Math.round(10 * page.k)
                spacing: Math.round(8 * page.k)
                KeyCap {
                    anchors.verticalCenter: words.verticalCenter
                    c: page.c; keys: page.tv ? "B" : "Esc"; capSize: Math.round(22 * page.k)
                }
                Text {
                    id: words
                    text: page.inside ? "Back" : "All games"
                    color: page.c.dim
                    font { family: page.c.font; pixelSize: Theme.px(13 * page.k) }
                    TapHandler { onTapped: if (!page.leave()) page.back() }
                }
            }
        }
    }

    GameKeys {
        id: line
        anchors.fill: parent
        visible: false
        c: page.c
        k: page.k
        tv: page.tv
        title: (page.game ? page.game.name : "") + ": launch options"
        property bool asked: false       // B again leaves what was written
        onTextChanged: asked = false
        onVisibleChanged: { asked = false; if (!visible) page.written() }
        onSaved: text => { visible = false; if (changed) page.settings.set(["options=" + text, "from=" + was]) }
        onClosed: {
            if (changed && !asked) { asked = true; page.said((page.tv ? "B" : "Esc") + " again leaves it unsaved", false) }
            else visible = false
        }
    }
}
