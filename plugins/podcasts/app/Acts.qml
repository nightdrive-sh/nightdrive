import QtQuick

// What is done to episodes and podcasts, by a key, a button or the menu alike, each with its way back: ⌘Z and the
// toast's Undo give the commands that put it as it was.
Item {
    id: root
    required property var store
    required property var player
    required property var downloads
    required property var toast
    property bool changing: false           // another episode is being started

    function feedOf(e) { return e.feed ? ["--feed", e.feed] : [] }
    function some(list) { return list.length === 1 ? "“" + list[0].title + "”" : list.length + " episodes" }
    function told(text, back, then) {
        toast.show(text, back && back.length ? { action: "Undo", run: () => store.run(back, then) } : {})
    }
    function place(e) { return store.queue.findIndex(q => q.id === e.id) + 1 }      // in Up Next from 1, 0: not there

    // --- Playing ---
    // waits: it is the one to play, but silent until asked
    function play(e, waits) {
        if (!e || changing) return
        if (store.now && store.now.id === e.id) { if (!waits) player.toggle(); return }
        const before = player.playing ? [player.placed()] : []
        player.halt()
        player.own = false
        changing = true
        player.coming = !waits
        store.run(before.concat([["now", e.id].concat(feedOf(e))]), ok => {
            changing = false
            const on = player.coming        // not paused meanwhile
            player.coming = false
            if (on && ok && store.now && store.now.id === e.id) player.play()
        })
    }
    // Heard to its end: the next of Up Next goes on
    function finish(id) {
        player.coming = store.queue.length > 0
        store.run([["played", id]], ok => {
            if (changing) return            // one was picked meanwhile
            const on = player.coming
            player.coming = false
            if (ok && !player.playing && store.queue.length) play(store.queue[0], !on)
        })
    }

    // --- Up Next ---
    function queueUp(list, first) {
        const some_ = list.filter(e => !store.now || store.now.id !== e.id)
        if (!some_.length) { if (list.length) told("It is the one playing"); return }
        const back = some_.map(e => place(e) ? ["queue", "add", e.id, "--at", String(place(e))] : ["queue", "remove", e.id])
        const order = first ? some_.slice().reverse() : some_
        store.run(order.map(e => ["queue", "add", e.id].concat(first ? ["--first"] : [], feedOf(e))))
        told(first ? (some_.length === 1 ? "Plays next" : "They play next") : "Added to Up Next", back)
    }
    function unqueue(list) {
        const there = list.filter(e => place(e)).sort((a, b) => place(a) - place(b))
        if (!there.length) return
        store.run(there.map(e => ["queue", "remove", e.id]))
        told("Removed from Up Next", there.map(e => ["queue", "add", e.id, "--at", String(place(e))].concat(feedOf(e))))
    }
    function toggleQueued(list) { if (list.length && list.every(e => place(e))) unqueue(list); else queueUp(list) }
    // to: its new place from 1. Shown at once: the command's answer comes a moment later
    function move(e, to) {
        const was = place(e)
        to = Math.max(1, Math.min(store.queue.length, to))
        if (!was || was === to) return
        const q = store.queue.filter(x => x.id !== e.id)
        q.splice(to - 1, 0, store.queue[was - 1])
        store.queue = q
        store.text = ""
        store.run([["queue", "move", e.id, String(to)]])
    }

    // --- Heard or not ---
    function mark(list) {
        if (!list.length) return
        const heard = !list.every(e => e.played), those = list.filter(e => e.played !== heard)
        const back = [], files = heard ? those.filter(e => downloads.state(e.id) === "here") : []     // they go as heard
        for (const e of those.slice().sort((a, b) => place(a) - place(b))) {
            if (!heard) { back.push(["played", e.id].concat(feedOf(e))); continue }
            const now = store.now && store.now.id === e.id
            back.push(["place", e.id, player.placeOf(e).toFixed(1)].concat(feedOf(e)))
            if (place(e)) back.push(["queue", "add", e.id, "--at", String(place(e))].concat(feedOf(e)))
            if (now) { back.push(["now", e.id].concat(feedOf(e))); player.halt(); player.own = false }
        }
        store.run(those.map(e => [heard ? "played" : "unplayed", e.id].concat(feedOf(e))))
        told(heard ? "Marked as played" : "Marked as not played", back, () => { for (const e of files) downloads.add(e) })
    }

    // --- Downloads ---
    function download(e) {
        const s = downloads.state(e.id)
        if (s) { downloads.drop(e.id); told(s === "here" ? "Removed from this computer" : "Not downloaded") }
        else { downloads.add(e); told("Downloading " + some([e])) }
    }

    // --- Podcasts ---
    function subscribe(p) {
        if (p.subscribed) {
            store.run([["unsubscribe", p.id]], ok => {
                if (!ok) return
                toast.show("Unsubscribed from " + p.title, { action: "Undo", run: () => store.subscribe(p.feed) })
            })
            return
        }
        toast.show("Subscribing…", { busy: true, sticky: true })
        store.subscribe(p.feed, d => {
            if (d) toast.show("Subscribed to " + d.title, { action: "Undo", run: () => store.run([["unsubscribe", d.id]]) })
        })
    }
}
