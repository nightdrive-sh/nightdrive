.pragma library

// Shared with Companion's page as it is (config/companion/lib/sharedjs.py, #4198): plain JavaScript, no QML.
// A task's type (#3898, lib/kind.py): bug, feature or idea, a small fixed set. Their names, glyphs and tints for the
// row's chip (KindChip), the page's pick and the menus (KindMenu)
var all = [
    { id: "bug", label: "Bug", plural: "Bugs", icon: "bug" },
    { id: "feature", label: "Feature", plural: "Features", icon: "sparkles" },
    { id: "idea", label: "Idea", plural: "Ideas", icon: "lightbulb" }
]

function of(id) {
    for (var i = 0; i < all.length; i++) if (all[i].id === id) return all[i]
    return null
}

function label(id) { var k = of(id); return k ? k.label : "" }

// A bug in the danger colour, as something broken; a feature in the theme's; an idea in the warning's, a lamp's
function tint(c, id) { return id === "bug" ? c.danger : id === "feature" ? c.primary : id === "idea" ? c.warning : c.faint }
