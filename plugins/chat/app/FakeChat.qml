import QtQuick
import "Fake.js" as Fake
import "Nick.js" as Nick

// The connection the window talks to, made up (#5147): Fake.js's channels, people and lines, kept in memory. The real
// one (#5148, #5149) takes its place with the same properties, functions and signal, so the window doesn't change:
//
//   me, started                          the user's nickname; "" until the first start
//   channels [{ id, name, network, networkName, topic, people }]
//   conversations [{ id, nick, network, networkName, here }]   with one person
//   revision                             bumped on every change to lines, read places, who is here
//   messages(id) [{ from, text, time, kind: msg | action | join | part }], read(id) how many are seen, seen(id)
//   unread(id), mentions(id)             counts for the sidebar
//   people(id) [{ nick, here, op, voice }], person(nick, network) { nick, here }
//   send(id, text), join(network, name) → id, leave(id), talkTo(nick, network) → id
//   search(text) [{ network, networkName, name, topic, people, joined }], suggestions(), start(nick, picks)
//   arrived(id, from, text)              a line from someone else: the window tells of it
QtObject {
    id: root
    property string me: ""
    readonly property bool started: me !== ""
    property var channels: []
    property var conversations: []
    property int revision: 0
    signal arrived(string id, string from, string text)

    // id → { lines, read, here, away, ops } for channels; { lines, read } for conversations
    property var log: ({})

    function networkName(n) { return Fake.NETWORKS[n] || n }
    function idOf(network, name) { return network + "/" + name.toLowerCase() }
    function stamp(minutesAgo) { return new Date(Date.now() - minutesAgo * 60000).toISOString() }
    function mine(text) { return text.split("{me}").join(root.me) }
    function line(l) {
        const from = l[1] === "{me}" ? root.me : l[1], t = l[2]
        if (t === "+" || t === "-") return { from: from, text: "", time: stamp(l[0]), kind: t === "+" ? "join" : "part" }
        const action = t.startsWith("* ")
        return { from: from, text: mine(action ? t.slice(2) : t), time: stamp(l[0]), kind: action ? "action" : "msg" }
    }
    function changed() { revision++ }

    function messages(id) { return log[id] ? log[id].lines : [] }
    function read(id) { return log[id] ? log[id].read : 0 }
    function seen(id) { if (log[id] && log[id].read !== log[id].lines.length) { log[id].read = log[id].lines.length; changed() } }
    function unread(id) {
        const l = log[id]
        return l ? l.lines.slice(l.read).filter(m => m.kind === "msg" || m.kind === "action").length : 0
    }
    // A line naming the user, in a channel; in a conversation with one person every line is to them
    function mentions(id) {
        const l = log[id]
        if (!l) return 0
        if (!id.split("/")[1].startsWith("#")) return unread(id)
        return l.lines.slice(l.read).filter(m => m.from !== me && named(m.text)).length
    }
    function named(text) { return Nick.names(text, me) }

    function people(id) {
        const l = log[id]
        if (!l || !l.here) return []
        const p = (n, here) => ({ nick: n, here: here, op: (l.ops || []).indexOf(n) >= 0, voice: (l.voices || []).indexOf(n) >= 0 })
        return l.here.map(n => p(n, true)).concat(l.away.map(n => p(n, false)))
    }
    function person(nick, network) {
        const p = Fake.PEOPLE[nick]
        if (p) return { nick: nick, here: p.here }
        // Anyone else is here if a channel says so
        const inChannel = channels.some(c => c.network === network && (log[c.id].here || []).indexOf(nick) >= 0)
        return { nick: nick, here: inChannel }
    }

    function send(id, text) {
        const l = log[id]
        if (!l || !text.trim()) return
        const action = text.startsWith("/me ")
        l.lines.push({ from: me, text: action ? text.slice(4) : text, time: new Date().toISOString(), kind: action ? "action" : "msg" })
        l.read = l.lines.length
        changed()
        // Someone here answers a moment later, so a conversation can be tried
        const c = conversations.find(x => x.id === id)
        if (c && c.here) later(2500, () => {
            if (!conversations.some(x => x.id === id)) return      // closed meanwhile
            l.lines.push({ from: c.nick, text: Fake.REPLIES[l.lines.length % Fake.REPLIES.length], time: new Date().toISOString(), kind: "msg" })
            changed()
            arrived(id, c.nick, l.lines[l.lines.length - 1].text)
        })
    }

    function join(network, name) {
        const id = idOf(network, name)
        if (channels.some(c => c.id === id)) return id
        const known = Fake.CHANNELS.find(c => idOf(c.network, c.name) === id)
        const found = Fake.DIRECTORY.find(c => idOf(c.network, c.name) === id)
        const src = known || found || { network: network, name: name, topic: "", people: 1 }
        if (log[id]) {}       // joined again (Undo): its lines and read place as they were
        else if (known) log[id] = { lines: known.lines.map(line), read: known.read, here: known.here.map(mine), away: known.away.slice(),
                                    ops: (known.ops || []).map(mine), voices: (known.voices || []).slice() }
        else log[id] = { lines: [{ from: me, text: "", time: new Date().toISOString(), kind: "join" }], read: 1, here: [me], away: [] }
        channels = channels.concat([{ id: id, name: src.name, network: network, networkName: networkName(network),
                                      topic: src.topic, people: src.people, modes: src.modes || "nt" }])
        changed()
        return id
    }
    function leave(id) {
        channels = channels.filter(c => c.id !== id)
        conversations = conversations.filter(c => c.id !== id)
        changed()
    }
    function talkTo(nick, network) {
        const id = idOf(network, nick)
        if (!conversations.some(c => c.id === id)) {
            const known = Fake.CONVERSATIONS.find(c => idOf(c.network, c.nick) === id)
            if (!log[id]) log[id] = known ? { lines: known.lines.map(line), read: known.read } : { lines: [], read: 0 }
            conversations = conversations.concat([{ id: id, nick: nick, network: network, networkName: networkName(network),
                                                    here: person(nick, network).here }])
            changed()
        }
        return id
    }

    // Biggest first; an empty search lists them all
    function search(text) {
        const q = text.trim().toLowerCase().replace(/^#/, "")
        return Fake.DIRECTORY.filter(c => !q || c.name.toLowerCase().indexOf(q) >= 0 || c.topic.toLowerCase().indexOf(q) >= 0)
            .map(c => ({ network: c.network, networkName: networkName(c.network), name: c.name, topic: c.topic,
                         people: c.people, joined: channels.some(x => x.id === idOf(c.network, c.name)) }))
            .sort((a, b) => b.people - a.people)
    }
    function suggestions() {
        return Fake.SUGGESTED.map(s => {
            const d = Fake.DIRECTORY.find(c => c.network === s.network && c.name === s.name)
            return { network: s.network, networkName: networkName(s.network), name: s.name, why: s.why, picked: s.picked,
                     people: d ? d.people : 0 }
        })
    }
    // The first start: the nickname, the channels picked; a little later the first private message comes in
    function start(nick, picks) {
        me = nick
        for (const p of picks) join(p.network, p.name)
        later(8000, () => {
            // A new conversation, not the one the demo has with them
            const first = idOf(Fake.FIRST_DM.network, Fake.FIRST_DM.nick)
            if (!log[first]) log[first] = { lines: [], read: 0 }
            const id = talkTo(Fake.FIRST_DM.nick, Fake.FIRST_DM.network)
            log[id].lines.push({ from: Fake.FIRST_DM.nick, text: mine(Fake.FIRST_DM.text), time: new Date().toISOString(), kind: "msg" })
            changed()
            arrived(id, Fake.FIRST_DM.nick, mine(Fake.FIRST_DM.text))
        })
    }
    // Everything at once, as after a while of use (the pictures, `qs ipc call chat demo`)
    function demo(nick) {
        me = nick
        for (const c of Fake.CHANNELS) join(c.network, c.name)
        for (const c of Fake.CONVERSATIONS) talkTo(c.nick, c.network)
    }

    function later(ms, fn) {
        const t = Qt.createQmlObject("import QtQuick; Timer { running: true }", root)
        t.interval = ms
        t.triggered.connect(() => { fn(); t.destroy() })
    }
}
