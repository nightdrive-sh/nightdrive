import QtQuick
import qs.kit

// ⌘K (#5820): every source under its heading, the folded groups' too: dozens of units, most of them folded away. The
// one picked shows in the sidebar, its group unfolded.
AppGoTo {
    id: root
    required property var nav               // SourceSidebar: the groups, label(), glyph(), unfold()
    signal went(string id)
    placeholder: "Go to a log"
    places: () => {
        const rows = (list, section) => list.map(s => ({ text: nav.label(s), glyph: nav.glyph(s), id: s.id, section: section,
                                                         detail: s.missing ? "not there yet" : s.denied ? "locked" : s.running === false ? "stopped" : "" }))
        return rows(nav.pinned, "").concat(rows(nav.files, "Files"), rows(nav.web, "Web"), rows(nav.boxes, "Containers"),
                                           rows(nav.remote, "Remote"), rows(nav.own, "Nightdrive"), rows(nav.units, "Your units"))
    }
    onPicked: place => { nav.unfold(place.id); went(place.id) }
}
