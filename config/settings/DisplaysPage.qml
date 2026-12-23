import qs.prefs

// Displays: the brightnesses and night light (the launcher's DisplayLevels). The screens' picture and their own settings are
// one view (displays/ArrangeView.qml), which each of its rows opens at its part. Other displays still opens the launcher
SettingsPage {
    id: page
    function read() { light.read() }
    Brightness { id: light; active: page.active }

    function level(which) {
        return { kind: "slider", off: light[which] < 0, value: Math.max(0, light[which]), set: v => light.set(v, which), step: d => light.step(d, which) }
    }
    controls: ({
        "brightness": level("screen"),
        "keyboard-backlight": level("keys"),
        "night-light": { kind: "switch", on: light.night === "on", set: on => light.setNight(on) },
        "arrange-displays": { kind: "view", view: "displays" },
        "resolution": { kind: "view", view: "displays", at: "resolution" },
        "scale": { kind: "view", view: "displays", at: "scale" },
        "refresh-rate": { kind: "view", view: "displays", at: "refresh-rate" }
    })
}
