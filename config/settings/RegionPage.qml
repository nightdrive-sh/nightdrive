import qs.prefs

// Region: how dates and times are written (the launcher's RegionLevels)
SettingsPage {
    RegionPrefs { id: region }
    controls: ({
        "date-time": { kind: "list", rows: region.keys.map(k => ({ id: k, name: region.nameOf(k), glyph: "calendar", detail: region.sample(k),
            on: k === region.current, pick: () => region.set(k) })) }
    })
}
