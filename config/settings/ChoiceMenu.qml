import qs.kit

// A choice's options under its row, the one in use checked, or by its colour's dot and its word
AppMenu {
    id: root
    property var control: null              // SettingsPage's: read anew as it changes, while the menu stays open
    property var row: null
    readonly property var options: !control || !control.options ? [] : control.options.map(o => ({
        id: o.id, text: o.name, dot: o.color || "", stay: control.stay === true,
        icon: o.icon, line: o.line === true, glyph: o.id === control.value ? "check" : o.glyph || "check", tint: o.id === control.value ? c.accent : o.glyph ? undefined : "transparent",
        detail: o.id === control.value && (o.color || o.icon) ? "Current" : o.detail || "" }))
    search: !!control && control.search === true
    menuWidth: 280
    offsetX: anchorItem ? anchorItem.width - menuWidth : 0      // under the value, at the row's right end
    onOptionsChanged: if (shown) refresh(options)
    signal asked(var question, var act)
    onPicked: item => {
        const c = control, question = c.ask ? c.ask(item.id) : null
        if (question) asked(question, () => c.pick(item.id)); else c.pick(item.id)
    }
    function show(anchor, from) {
        row = from
        // An add row has none in use: on the first
        open(anchor, options, control.value === undefined ? 0 : options.findIndex(o => o.id === control.value))
    }
}
