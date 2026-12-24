import Quickshell
import Quickshell.Wayland

// The open windows' classes, one of each app (not Quickshell's own: the launcher, Mail), and an app's name and icon by it
Scope {
    function classes() {
        return Array.from(new Set(ToplevelManager.toplevels.values.map(t => t.appId || ""))).filter(c => c && c !== "org.quickshell")
    }

    // The .desktop entry's name and icon (as SharePicker finds them), else the class itself
    function appOf(cls) {
        const c = cls.toLowerCase()
        const all = DesktopEntries.applications.values
        const e = all.find(d => (d.startupClass || "").toLowerCase() === c)
               || all.find(d => d.id.replace(/\.desktop$/, "").toLowerCase() === c)
               || DesktopEntries.heuristicLookup(cls)
        return { id: cls, name: e ? e.name : cls, icon: e ? e.icon : "" }
    }
}
