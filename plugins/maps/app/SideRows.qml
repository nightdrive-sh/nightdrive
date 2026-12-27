import QtQuick

// The sidebar's places as one list to the keys: Favourites, the saved routes, then Recents, each folded when it is long (FoldList). The keys only pass
// over a list's More…, and ⏎ opens it.
QtObject {
    id: root
    required property QtObject favourites
    required property QtObject lookup
    required property QtObject route
    required property QtObject trips    // SavedRoutes
    property string trip: ""            // the key of the saved route the keys are on: going past one doesn't open it
    property string blank: ""           // shell.qml's: Home or Work without an address, which the keys are on

    readonly property var favourite: favourites.of(lookup.place)
    // Home and Work are there without an address too, to be given one, but not as a route's end
    readonly property FoldList saved: FoldList {
        name: "favourites"
        moves: !root.route.open
        most: 10
        all: root.route.open ? root.favourites.list : root.favourites.rows
        current: root.blank && !root.lookup.place ? all.findIndex(f => f.empty && f.which === root.blank) : root.favourite ? all.indexOf(root.favourite) : -1
    }
    // Not over an open route: one of its places is picked from the rows then
    readonly property FoldList routes: FoldList {
        name: "routes"
        most: 5
        all: root.route.open ? [] : root.trips.list
        current: root.trip && !root.lookup.place ? all.findIndex(d => d.key === root.trip) : -1
    }
    // Without those that are favourites, which have their row over them
    readonly property FoldList late: FoldList {
        name: "recents"
        most: 5
        all: root.lookup.recents.filter(r => !root.favourites.of(r))
        current: root.lookup.place && !root.favourite ? all.findIndex(r => root.lookup.same(r, root.lookup.place)) : -1
    }
    readonly property var lists: [saved, routes, late]
    readonly property int count: lists.reduce((n, l) => n + l.count, 0)
    property string stood: ""           // the list whose More… the keys went to, and onMore while that row is there: a sync may take it
    readonly property string onMore: lists.some(l => l.name === stood && l.more) ? stood : ""
    readonly property int index: {
        for (const l of lists) if (onMore ? l.name === onMore : l.index >= 0) return from(l) + (onMore ? l.count - 1 : l.index)
        return -1
    }
    function from(list) { return lists.slice(0, lists.indexOf(list)).reduce((n, l) => n + l.count, 0) }
    // Row i: { list, place }, without a place its More…; null when there is none
    function at(i) {
        for (const l of lists) {
            if (i < l.count) return i < 0 ? null : { list: l, place: l.rows[i] || null }
            i -= l.count
        }
        return null
    }
    // More… by ⏎: → the row the keys go to, the first of those it showed, or itself when it hid them
    function turn(list) {
        const first = from(list) + list.most
        list.open = !list.open
        return list.open ? first : from(list) + list.count - 1
    }

    // The user's own order: one after another ("" the first), which Home and Work, always first, have no part in
    signal moving(string key)           // the rows are about to change places by the keys
    function step(d) {
        const f = onMore ? null : favourite
        if (!saved.moves || !f || f.which) return false
        const own = saved.all.filter(p => !p.which), i = own.indexOf(f), j = i + d
        if (j < 0 || j >= own.length) return true
        moving(f.key)
        // Into those that don't show: they do then, so one sees where it goes
        if (saved.folded && saved.all.length - own.length + j >= saved.most) saved.open = true
        favourites.move(f.key, d > 0 ? own[j].key : j ? own[j - 1].key : "")
        return true
    }
    // Dropped, by the rows that show
    function drop(from, to) {
        const f = saved.rows[from], over = saved.rows[to > from ? to : to - 1]
        if (f && !f.which) favourites.move(f.key, over && !over.which ? over.key : "")
    }
}
