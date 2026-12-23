// Displays: the screens' picture and their own settings are one view (displays/ArrangeView.qml), which each of these rows opens
// at its part. The rest still opens the launcher's Settings › Display
SettingsPage {
    controls: ({
        "arrange-displays": { kind: "view", view: "displays" },
        "resolution": { kind: "view", view: "displays", at: "resolution" },
        "scale": { kind: "view", view: "displays", at: "scale" },
        "refresh-rate": { kind: "view", view: "displays", at: "refresh-rate" }
    })
}
