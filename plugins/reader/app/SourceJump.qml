import QtQuick
import qs.kit

// ⌘K (#5820): every source by its name: New, Read later and Saved, all the feeds in the sidebar's order, those it keeps
// behind More too, and the library.
AppGoTo {
    id: root
    required property var app               // the window: sources, feedList, sourceOf(), pickSource()
    placeholder: "Go to a feed"
    places: () => {
        const row = (s, section) => ({ text: s.name, glyph: s.glyph, detail: s.error ? "didn't load" : String(s.count || ""),
                                       detailTint: s.error ? c.danger : undefined, key: s.key, section: section })
        const of = kinds => app.sources.filter(s => kinds.indexOf(s.kind) >= 0)
        return of(["new", "later", "saved"]).map(s => row(s, ""))
            .concat(app.feedList.map(f => row(app.sources[app.sourceOf(f.id)], "Feeds")),
                    of(["books", "magazines"]).map(s => row(s, "Library")))
    }
    onPicked: place => app.pickSource(app.sourceOf(place.key))
}
