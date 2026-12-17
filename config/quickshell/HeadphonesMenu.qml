import QtQuick
import Quickshell

// Headphones (shown in the bar only while Bluetooth headphones are connected): select as output and pick the EasyEffects EQ preset
// (the connected headphones' own presets, see config/easyeffects/build-presets) and their noise cancelling state.
// Battery: AirPods per pod and case (hypr/scripts/headphones-ctl), other headphones the level BlueZ reports.
// AirPods settings… opens their own settings (AirPodsSettings.qml).
// Use for: music mode or headset mode (the microphone), as picking the headphones' microphone in the Sound menus does
// (hypr/scripts/bt-mic).
// Info and changes: ~/.config/topbar/scripts/eq (info / set / toggle). The preset is saved as the headphones' autoload profile.
Column {
    id: m
    width: parent ? parent.width : 300
    spacing: 8

    readonly property string eq: Quickshell.env("HOME") + "/.config/topbar/scripts/eq"
    readonly property var presetInfo: ({
        "Neutral": { icon: "audio-lines", detail: "AutoEq" },
        "Bass":    { icon: "speaker",       detail: "more bass" },
        "Voice":   { icon: "speech",      detail: "podcasts, calls" }
    })
    readonly property var ancInfo: ({
        "Noise cancelling": { icon: "ear-off" },
        "Adaptive":         { icon: "sparkles" },
        "Transparency":     { icon: "ear" },
        "Passive":          { icon: "mic-audio-lines" }
    })
    // the measured modes, in the order above
    readonly property var ancModes: (info.ancModes || []).slice().sort((a, b) => {
        const k = Object.keys(ancInfo), ia = k.indexOf(a), ib = k.indexOf(b)
        return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b)
    })
    property var info: ({})
    property real maxShown: -1   // while dragging the Volume limit slider (saved on release)
    readonly property bool eqOn: !!info.preset && info.preset !== "off"
    readonly property var pods: (info.airpods && info.airpods.pods) || ({})
    readonly property var podRows: ["left", "right", "case"].filter(k => pods[k]).map(k => Object.assign({ key: k }, pods[k]))
    readonly property bool hasBattery: podRows.length > 0 || /^\d+$/.test(info.battery || "")
    function podStatus(p) {
        if (p.key === "case") return p.stale ? "earlier" : p.charging ? "charging" : ""
        return { ear: "in ear", out: "out", case: "in case" }[p.where] || ""
    }
    signal close()

    function refresh() { infoProc.running = true; if (!btStateProc.running) btStateProc.running = true }
    function run(args) { setProc.run([m.eq].concat(args)) }
    Component.onCompleted: refresh()
    // Every 2 s; every 0.4 s while a picked listening mode is on its way to the headphones
    Timer { interval: m.ancPending !== "" ? 400 : 2000; repeat: true; running: true; onTriggered: m.refresh() }
    // The listening mode picked in the menu until the headphones report it (busy dots on its row); gives up after 10 s
    property string ancPending: ""
    Timer { id: ancGiveUp; interval: 10000; onTriggered: m.ancPending = "" }

    Sh {
        id: infoProc
        command: [m.eq, "info"]
        onResult: text => {
            try { m.info = JSON.parse(text) } catch (e) {}
            if (m.info.anc === m.ancPending) m.ancPending = ""
        }
    }
    // Use for: these headphones' mode, if they have a headset mode ({ card, name, mode }), and the one being switched to
    readonly property string btMic: Quickshell.env("HOME") + "/.config/hypr/scripts/bt-mic"
    property var btStates: []
    // The connected headphones' card: bluez_output.<MAC>.<n> -> bluez_card.<MAC>. Derived, so it shows as soon as both
    // eq info and bt-mic state are in, whichever comes last
    readonly property var btState: {
        const mac = ((m.info.sink || "").match(/^bluez_output\.([0-9A-F_]+)/) || [])[1]
        return (mac && m.btStates.find(d => d.card === "bluez_card." + mac)) || null
    }
    property string modePending: ""
    property bool modeFailed: false
    Sh {
        id: btStateProc
        command: [m.btMic, "state"]
        onResult: text => {
            try { m.btStates = JSON.parse(text) } catch (e) {}
        }
    }
    Sh {
        id: modeProc
        script: 'if [ "$MODE" = headset ]; then "$BTMIC" use "$CARD"; else "$BTMIC" release; fi'
        onResult: () => { m.modeFailed = modeProc.exitCode !== 0; m.modePending = ""; btStateProc.running = true }
    }
    function setMode(mode) {
        if (!m.btState || m.btState.mode === mode || m.modePending !== "") return
        m.modePending = mode; m.modeFailed = false
        modeProc.environment = { "BTMIC": m.btMic, "MODE": mode, "CARD": m.btState.card }
        modeProc.running = true
    }
    // One at a time, in order: `eq set` can take over a second (it starts EasyEffects), and a Process set running again
    // meanwhile does nothing, so a volume limit or listening mode right after a preset was dropped (#4762)
    ShQueue {
        id: setProc
        onDone: if (!busy) { m.refresh(); TopBar.refresh("headphones") }
    }

    MenuHeader { width: parent.width; title: "Headphones" }

    MenuRow {
        width: parent.width
        icon: "headphones"
        label: m.info.name || "Not connected"
        detail: m.info.codec || ""
        active: !!m.info.default
        checkIcon: m.info.default ? "check" : ""
        hoverCheckIcon: m.info.default ? "unplug" : ""
        // Already the output: a click disconnects the headphones (the MAC is in the sink name, bluez_output.C4_6E_….1).
        // Otherwise it makes them the output.
        onClicked: {
            if (!m.info.sink) return
            const mac = (m.info.sink.match(/^bluez_output\.([0-9A-F_]{17})/) || [])[1]
            if (m.info.default && mac) { Quickshell.execDetached(["bluetoothctl", "disconnect", mac.replace(/_/g, ":")]); m.close() }
            else { Quickshell.execDetached(["pactl", "set-default-sink", m.info.sink]); m.refresh() }
        }
    }

    MenuSection { visible: m.hasBattery; apart: true; title: "Battery" }
    Column {
        visible: m.hasBattery
        width: parent.width
        spacing: 10
        topPadding: 2; bottomPadding: 4
        Repeater {
            model: m.podRows
            delegate: BatteryBar {
                required property var modelData
                width: parent.width
                label: ({ left: "Left", right: "Right", case: "Case" })[modelData.key]
                level: modelData.level
                charging: modelData.charging
                stale: !!modelData.stale
                status: m.podStatus(modelData)
            }
        }
        BatteryBar {
            visible: m.podRows.length === 0
            width: parent.width
            level: parseInt(m.info.battery) || 0
            status: level < 20 ? "low" : ""
        }
    }

    // The headphones' listening mode: Sony headphones and AirPods switch to it and report it (hypr/scripts/headphones-ctl); for others it only
    // tells the EQ which measurement to use (headphones measured in several modes, see config/easyeffects/headphones.example.tsv)
    MenuSection { visible: m.ancModes.length > 1; apart: true; title: "Listening mode" }
    Column {
        visible: m.ancModes.length > 1
        width: parent.width
        spacing: 2
        Repeater {
            model: m.ancModes
            delegate: MenuRow {
                required property string modelData
                width: parent.width
                icon: (m.ancInfo[modelData] || { icon: "headphones" }).icon
                label: modelData
                active: m.info.anc === modelData
                checkIcon: active ? "check" : ""
                busy: m.ancPending === modelData
                onClicked: if (!active && m.ancPending === "") { m.ancPending = modelData; ancGiveUp.restart(); m.run(["anc", modelData]) }
            }
        }
    }
    MenuNote {   // headphones that can't tell their mode (headphones-ctl handles Sony's and AirPods': the list then follows them)
        visible: m.ancModes.length > 1 && !m.info.ancControlled
        text: "Pick the mode set on the headphones: the EQ follows it."
    }

    // Use for: music mode (A2DP: the best quality, no microphone) or headset mode (HFP: their microphone, plainer sound)
    MenuSection { visible: m.btState !== null; apart: true; title: "Use for" }
    Column {
        visible: m.btState !== null
        width: parent.width
        spacing: 2
        Repeater {
            model: [{ mode: "music", label: "Music", icon: "music", detail: "best quality" },
                    { mode: "headset", label: "Calls", icon: "mic", detail: "microphone on" }]
            delegate: MenuRow {
                required property var modelData
                width: parent.width
                icon: modelData.icon
                label: modelData.label
                active: !!m.btState && m.btState.mode === modelData.mode
                checkIcon: active ? "check" : ""
                busy: m.modePending === modelData.mode
                danger: m.modeFailed && modelData.mode === "headset" && !active
                detail: danger ? "didn't switch" : modelData.detail
                onClicked: m.setMode(modelData.mode)
            }
        }
    }

    // A header like the Sound menu's Microphone: its own on/off toggle
    MenuHeader { width: parent.width; apart: true; title: "Equalizer"; showToggle: true; checked: m.eqOn; onToggled: m.run(["toggle"]) }

    Column {
        width: parent.width
        spacing: 2
        Repeater {
            // known presets first in this order, others (made in EasyEffects) after them
            model: (m.info.presets || []).slice().sort((a, b) => {
                const k = Object.keys(m.presetInfo), ia = k.indexOf(a), ib = k.indexOf(b)
                return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b)
            })
            delegate: MenuRow {
                required property string modelData
                width: parent.width
                icon: (m.presetInfo[modelData] || { icon: "sliders-horizontal" }).icon
                label: modelData
                detail: (m.presetInfo[modelData] || { detail: "" }).detail
                active: m.info.preset === modelData
                checkIcon: active ? "check" : ""
                onClicked: m.run(["set", active ? "Off" : modelData])   // clicking the selected one turns the EQ off
            }
        }
    }
    MenuNote {
        visible: !!m.info.sink && !m.info.default
        text: "Sound is playing from another output. The EQ takes effect when the headphones are selected."
    }

    // Volume limit per headphones: switching to them (e.g. from a Mac) at full volume can be painfully loud.
    // hypr/scripts/bt-audio-follow turns any louder volume down to it.
    MenuSection { apart: true; title: "Volume limit" }
    Row {
        width: parent.width
        spacing: 12
        readonly property real value: m.maxShown >= 0 ? m.maxShown : (m.info.maxVolume || 100) / 100
        Text {
            id: maxIcon
            width: 22
            anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignHCenter
            text: Icons.g("volume-2")
            color: Theme.dim
            font { family: Icons.family; pixelSize: 18 }
        }
        Slider {
            width: parent.width - maxIcon.width - maxPct.width - 24
            anchors.verticalCenter: parent.verticalCenter
            value: parent.value
            onMoved: v => m.maxShown = Math.max(0.1, Math.round(v * 20) / 20)   // steps of 5 %, at least 10 %
            onPressedChanged: if (!pressed && m.maxShown >= 0) {
                m.run(["max-volume", String(Math.round(m.maxShown * 100))])
                m.info = Object.assign({}, m.info, { maxVolume: Math.round(m.maxShown * 100) })
                m.maxShown = -1
            }
        }
        Text {
            id: maxPct
            width: 44
            anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignRight
            text: parent.value >= 1 ? "Off" : Math.round(parent.value * 100) + "%"
            color: Theme.text
            font { family: Theme.font; pixelSize: Theme.size.body }
        }
    }

    MenuButton {
        visible: !!m.info.airpods
        width: parent.width
        gap: 20   // no divider above the buttons: the room sets them apart from the Volume limit slider
        icon: "headphones"
        label: "AirPods settings…"
        onClicked: { Quickshell.execDetached(["qs", "ipc", "call", "airpods", "open"]); m.close() }
    }
    MenuButton {
        width: parent.width
        gap: m.info.airpods ? 0 : 20
        icon: "sliders-horizontal"
        label: "EasyEffects…"
        onClicked: { Quickshell.execDetached(["easyeffects"]); m.close() }
    }
}
