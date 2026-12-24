import QtQuick
import Quickshell
import qs.prefs

// Headphones (shown in the bar only while Bluetooth headphones are connected): select as output and pick the EasyEffects EQ preset
// (the connected headphones' own presets, see config/easyeffects/build-presets) and their noise cancelling state.
// Battery: AirPods per pod and case (hypr/scripts/headphones-ctl), other headphones the level BlueZ reports.
// AirPods settings… opens their own settings (AirPodsSettings.qml).
// Use for: music mode or headset mode (the microphone), as picking the headphones' microphone in the Sound menus does
// (hypr/scripts/bt-mic).
// What it shows and changes is prefs/HeadphonePrefs.qml's, as in the launcher and Settings. The preset is saved as the headphones' autoload profile.
Column {
    id: m
    width: parent ? parent.width : 300
    spacing: 8

    readonly property var info: hp.info
    property real maxShown: -1   // while dragging the Volume limit slider (saved on release)
    signal close()
    HeadphonePrefs { id: hp; active: true; onTurned: TopBar.refresh("headphones") }

    MenuHeader { width: parent.width; title: "Headphones" }

    MenuRow {
        width: parent.width
        icon: "headphones"
        label: m.info.name || "Not connected"
        detail: m.info.codec || ""
        active: !!m.info.default
        checkIcon: m.info.default ? "check" : ""
        hoverCheckIcon: m.info.default ? "unplug" : ""
        // Already the output: a click disconnects the headphones.
        // Otherwise it makes them the output.
        onClicked: {
            if (!hp.there) return
            if (m.info.default) { hp.disconnect(); m.close() } else hp.use()
        }
    }

    MenuSection { visible: hp.batteries.length > 0; apart: true; title: "Battery" }
    Column {
        visible: hp.batteries.length > 0
        width: parent.width
        spacing: 10
        topPadding: 2; bottomPadding: 4
        Repeater {
            model: hp.podRows
            delegate: BatteryBar {
                required property var modelData
                width: parent.width
                label: ({ left: "Left", right: "Right", case: "Case" })[modelData.key]
                level: modelData.level
                charging: modelData.charging
                stale: !!modelData.stale
                status: hp.podStatus(modelData)
            }
        }
        BatteryBar {
            visible: hp.podRows.length === 0
            width: parent.width
            level: parseInt(m.info.battery) || 0
            status: level < 20 ? "low" : ""
        }
    }

    // The headphones' listening mode: Sony headphones and AirPods switch to it and report it (hypr/scripts/headphones-ctl); for others it only
    // tells the EQ which measurement to use (headphones measured in several modes, see config/easyeffects/headphones.example.tsv)
    MenuSection { visible: hp.hasAnc; apart: true; title: "Listening mode" }
    Column {
        visible: hp.hasAnc
        width: parent.width
        spacing: 2
        Repeater {
            model: hp.ancModes
            delegate: MenuRow {
                required property string modelData
                width: parent.width
                icon: hp.ancIcon(modelData)
                label: modelData
                active: m.info.anc === modelData
                checkIcon: active ? "check" : ""
                busy: hp.ancPending === modelData
                onClicked: hp.setAnc(modelData)
            }
        }
    }
    MenuNote {   // headphones that can't tell their mode (headphones-ctl handles Sony's and AirPods': the list then follows them)
        visible: hp.hasAnc && !m.info.ancControlled
        text: "Pick the mode set on the headphones: the EQ follows it."
    }

    // Use for: music mode (A2DP: the best quality, no microphone) or headset mode (HFP: their microphone, plainer sound)
    MenuSection { visible: hp.headset !== null; apart: true; title: "Use for" }
    Column {
        visible: hp.headset !== null
        width: parent.width
        spacing: 2
        Repeater {
            model: hp.uses
            delegate: MenuRow {
                required property var modelData
                width: parent.width
                icon: modelData.icon
                label: modelData.name
                active: !!hp.headset && hp.headset.mode === modelData.mode
                checkIcon: active ? "check" : ""
                busy: hp.modePending === modelData.mode
                danger: hp.modeFailed && modelData.mode === "headset" && !active
                detail: danger ? "didn't switch" : modelData.detail
                onClicked: hp.setMode(modelData.mode)
            }
        }
    }

    // A header like the Sound menu's Microphone: its own on/off toggle
    MenuHeader { width: parent.width; apart: true; title: "Equalizer"; showToggle: true; checked: hp.eqOn; onToggled: hp.toggleEq() }

    Column {
        width: parent.width
        spacing: 2
        Repeater {
            model: hp.presets
            delegate: MenuRow {
                required property string modelData
                width: parent.width
                icon: hp.presetOf(modelData).icon
                label: modelData
                detail: hp.presetOf(modelData).detail
                active: m.info.preset === modelData
                checkIcon: active ? "check" : ""
                onClicked: hp.setPreset(active ? "Off" : modelData)   // clicking the selected one turns the EQ off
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
    MenuSliderRow {
        icon: "volume-2"
        iconColor: Theme.dim
        value: m.maxShown >= 0 ? m.maxShown : hp.maxVolume
        text: value >= 1 ? "Off" : Math.round(value * 100) + "%"
        onMoved: v => m.maxShown = hp.limitStep(v)
        onReleased: if (m.maxShown >= 0) {
            hp.setMax(m.maxShown)
            m.maxShown = -1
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
