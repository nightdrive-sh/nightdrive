import QtQuick
import Quickshell
import Quickshell.Io
import "Fake.js" as Fake
import "Found.js" as Found
import "Nick.js" as Nick
import "Running.js" as Running

// The real connection (#5149), behind FakeChat's interface (its comment lists it), so the window doesn't change. It
// runs ../backend/chatd.py and keeps what it tells in memory: chatd speaks to soju, which stays on the networks and
// keeps the history, so the window has nothing of its own to save and gets everything anew when opened again.
// Beyond FakeChat's: loaded (chatd has said hello), status (connecting, or why it can't), directoryNote and
// wantDirectory() for the search, addressNote (who sees this computer's address), failed(text) (a message not
// delivered, a channel not joined); showDemo(nick) fills it with FakeChat's made-up world instead, for pictures.
QtObject {
    id: root
    property string me: ""
    readonly property bool started: me !== ""
    property bool loaded: false
    property string status: ""
    property bool statusBusy: false     // connecting (#5190): the toast turns and stays until the next status
    property var channels: []
    property var conversations: []
    property int revision: 0
    // Whether the window has the keyboard: chatd notifies a mention or a private line only without it (#5164)
    property bool focused: false
    onFocusedChanged: cmd({ cmd: "focus", on: focused })
    // Channels and people muted on every computer (network/target, lower case): no notifications from them
    property var muted: []
    function isMuted(id) { return muted.indexOf(id) >= 0 }
    function mute(id, on) { const l = log[id]; if (l) cmd({ cmd: "mute", network: l.network, target: l.target, on: on }) }
    signal arrived(string id, string from, string text)
    signal failed(string text)
    signal passwordShown(string network, string account, string password)
    signal opened(string id)            // /msg name typed (#5176): its conversation, to show
    signal serverAdded(string network)  // a server of one's own (#5197): known now, to look for a channel on
    signal serverRemoved(string network, string name, string why)    // #5200: why when it went by itself

    // One's name on each network (#5158): its reservation (reserve.py's states: offer, asking, code, link, browser,
    // done, none, unknown; "" nothing to show) and what the network calls one (taken: not the name asked for)
    property var names: ({})            // key → { state, how, nick, email, url, error, why, reserved }
    property var nicks: ({})            // key → { nick, wanted, taken, why }
    property var was: ({})              // key → { a nick in lower case: the names they had before, lower case (#5203) }
    function nameOn(net) { return names[net] || null }
    function nickOn(net) { return nicks[net] || null }
    function reserve(net, email) { cmd({ cmd: "reserve", network: net, value: email }) }
    function confirmCode(net, code) { cmd({ cmd: "code", network: net, value: code }) }
    function dismissName(net) { cmd({ cmd: "dismiss", network: net }) }
    function rename(net, nick) { cmd({ cmd: "rename", network: net, value: nick }) }
    function showPassword(net, where) { cmd({ cmd: "password", network: net, value: where || "" }) }
    // One's short description (#5220), the realname on every network ("" the nick), and others' as chatd tells them:
    // key → { nick in lower case: theirs, "" when it says nothing beyond their name }. Asked for when shown (who)
    property string about: ""
    property var realnames: ({})
    function setAbout(text) { if (demo) about = text.trim(); else cmd({ cmd: "about", value: text }) }
    function realname(net, nick) { return ((realnames[net] || {})[(nick || "").toLowerCase()]) || "" }
    function wantRealnames(net, target) {
        if (!net || !target || demo) return
        if (!isChannel(target) && (realnames[net] || {})[target.toLowerCase()] !== undefined) return
        cmd({ cmd: "who", network: net, target: target })
    }
    function patch(map, key, what) { const m = Object.assign({}, map); m[key] = what; return m }

    property var nets: ({})             // key → { name, address: shown | partly | hidden, about, own }
    // The networks one is on (a channel or a conversation there), in the order joined
    readonly property var mine: {
        const l = channels.map(c => c.network).concat(conversations.map(c => c.network))
        return l.filter((n, i) => l.indexOf(n) === i)
    }
    // A server of one's own (#5197), host or host:port: chatd checks it, and tells serverAdded or why not
    function addServer(text) {
        if (demo) failed("The demo has only its made-up networks")
        else cmd({ cmd: "server", value: text })
    }
    // ⋯ › Remove (#5200): out of every computer's Chat and of soju
    function removeServer(net) {
        if (demo) failed("The demo has only its made-up networks")
        else cmd({ cmd: "unserver", network: net })
    }
    property var suggested: []
    property var directory: []          // [{ network, name, people, topic }], biggest first
    property bool fetching: false
    property var directoryNotes: []     // the networks that didn't answer
    // The search asks every network straight, from this computer: said while it does, and when none answered
    readonly property string directoryNote: fetching && !directory.length
        ? "Asking the networks for their channels, a moment… They see this computer's address as it asks."
        : !directory.length && directoryNotes.length ? "Couldn't reach the networks to list their channels: try again later." : ""

    // id → { network, target, lines, read, marker, ids, names, away, ops }
    property var log: ({})

    // Said before the first connection, calmly: what others on the networks see of this computer
    readonly property string addressNote: {
        const by = w => Object.keys(nets).filter(k => nets[k].address === w).map(k => nets[k].name)
        const list = l => l.join(", ").replace(/, ([^,]*)$/, " and $1")
        const shown = by("shown"), hidden = by("hidden"), partly = by("partly")
        if (!shown.length) return ""
        const rest = (hidden.length ? list(hidden) + (hidden.length > 1 ? " hide it" : " hides it") : "")
            + (hidden.length && partly.length ? "; " : "") + (partly.length ? list(partly) + " shows only your provider's name" : "")
        return "Chat connects from this computer: others on " + list(shown)
            + " can see its internet address, which tells roughly where you are." + (rest ? " " + rest + "." : "")
    }

    property bool demo: false
    property Process proc: Process {
        command: ["python3", Quickshell.shellDir + "/../backend/chatd.py"]
        running: true
        stdinEnabled: true
        stdout: SplitParser {
            splitMarker: "\n"
            onRead: data => { try { root.handle(JSON.parse(data)) } catch (e) { console.warn("chat:", e, data.slice(0, 200)) } }
        }
        stderr: SplitParser { onRead: data => console.warn("chatd:", data) }
        onExited: code => { if (!root.demo) root.status = "Chat's connection stopped (" + code + "): chat restart opens it again" }
    }
    function cmd(c) { if (!demo) proc.write(JSON.stringify(c) + "\n") }

    function networkName(n) { return nets[n] ? nets[n].name : n }
    function idOf(network, name) { return network + "/" + name.toLowerCase() }
    function isChannel(name) { return /^[#&]/.test(name) }
    function changed() { revision++ }
    function entry(network, target) {
        const id = idOf(network, target)
        if (!log[id]) log[id] = { network: network, target: target, lines: [], read: 0, marker: "", ids: {}, names: [], away: [], ops: [], voices: [],
                                     more: false, loading: false, edge: "" }
        return log[id]
    }

    // -- what chatd tells
    function handle(e) {
        const net = e.network
        switch (e.event) {
        case "hello":
            nets = e.networks; suggested = e.suggested; me = e.nick; loaded = true
            cmd({ cmd: "focus", on: focused }); break
        case "networks": nets = e.networks; break
        case "server": serverAdded(net); break
        case "unserver": serverRemoved(net, e.name, e.why || ""); break
        case "status": statusBusy = !!e.busy; status = e.text; break
        case "muted": muted = e.keys; break
        case "about": about = e.text; break
        case "realnames": {
            const m = Object.assign({}, realnames[net] || {})
            // null: unknown again (they left, or the name is someone else's now): asked anew when shown
            for (const n in e.names) { if (e.names[n] === null) delete m[n.toLowerCase()]; else m[n.toLowerCase()] = e.names[n] }
            realnames = patch(realnames, net, m)
            changed(); break
        }
        case "down":       // never came up: the rows added for it would wait for ever
            channels = channels.filter(c => c.network !== net)
            failed("Couldn't connect to " + networkName(net) + ": " + e.why)
            changed(); break
        case "joined": addChannel(net, e.channel); break
        case "parted":
            channels = channels.filter(c => c.id !== idOf(net, e.channel))
            if (e.why) failed(e.why)
            changed(); break
        case "topic": patchChannel(net, e.channel, { topic: e.topic }); break
        case "modes": patchChannel(net, e.channel, { modes: e.modes }); break      // its flags: +t, +s (#5205)
        case "names": {
            const l = entry(net, e.channel)
            l.names = e.nicks; l.away = e.away; l.ops = e.ops || []; l.voices = e.voices || []
            patchChannel(net, e.channel, { people: e.nicks.length }); break
        }
        case "member": {
            const l = entry(net, e.channel)
            if (e.kind === "join" && l.names.indexOf(e.nick) < 0) l.names = l.names.concat([e.nick])
            if (e.kind === "part") { l.names = l.names.filter(n => n !== e.nick); l.ops = l.ops.filter(n => n !== e.nick); l.voices = l.voices.filter(n => n !== e.nick) }
            push(l, { from: e.nick, text: "", time: new Date().toISOString(), kind: e.kind })
            patchChannel(net, e.channel, { people: l.names.length }); break
        }
        case "renamed": {
            // Someone's /nick (#5203): their lines keep the old name, so the panel looks their time up under each
            // name they had since Chat started (vallu → vallu_afk → vallu again)
            const m = Object.assign({}, was[net] || {}), to = e.to.toLowerCase()
            m[to] = [e.nick.toLowerCase()].concat(m[e.nick.toLowerCase()] || []).filter((n, i, a) => n !== to && a.indexOf(n) === i)
            was = patch(was, net, m)
            changed(); break
        }
        case "away":
            for (const id in log) if (log[id].network === net && log[id].names.length) {
                const a = log[id].away.filter(n => n !== e.nick)
                log[id].away = e.away ? a.concat([e.nick]) : a
            }
            changed(); break
        case "here":
            conversations = conversations.map(c => c.network === net && c.nick.toLowerCase() === e.nick.toLowerCase()
                                              ? Object.assign({}, c, { here: e.here }) : c)
            break
        case "conversation":
            addConversation(net, e.nick)
            if (e.open) opened(idOf(net, e.nick))
            break
        case "msg": message(e); break
        case "history": history(e); break
        case "older": older(e); break
        case "found":
            if (found.id === idOf(net, e.target) && found.text === e.text)
                found = { id: found.id, text: found.text, lines: e.lines, busy: false, error: e.error || "" }
            break
        case "around": around(e); break
        case "marker": {
            const l = log[idOf(net, e.target)]
            if (l) { l.marker = e.time; l.read = Math.max(l.read, readUpTo(l)); changed() }
            break
        }
        case "failed": {
            // Told in its conversation when it has one (a line typed, a message not delivered): a quiet line that stays
            // to be read, where a toast went before a long one was (Jari, #5202). Else, as before, a toast
            const l = e.target ? log[idOf(net, e.target)] : null
            if (l && (isChannel(e.target) ? channels.some(c => c.id === idOf(net, e.target))
                                          : conversations.some(c => c.id === idOf(net, e.target))))
                push(l, { from: "", text: e.why, time: new Date().toISOString(), kind: "note", answer: true })
            else failed(e.why)
            break
        }
        case "reserve": names = patch(names, net, Object.assign({}, e, e.state === "done" && names[net] ? { password: names[net].password } : {})); break
        case "account": names = patch(names, net, Object.assign({}, names[net] || {}, { account: e.account })); break
        case "nick":
            nicks = patch(nicks, net, e)
            if (e.taken && e.why) failed(e.why)
            break
        case "password":        // for the done card (kept with its name while the card shows), or asked in ⋯ (a toast)
            if (e.card) names = patch(names, net, Object.assign({}, names[net] || {}, { password: e.password }))
            else passwordShown(net, e.account, e.password)
            break
        case "directory": directory = e.channels; fetching = !!e.fetching; directoryNotes = e.notes || []; break
        }
    }

    function addChannel(net, name) {
        entry(net, name)
        if (channels.some(c => c.id === idOf(net, name))) return
        const d = directory.find(c => c.network === net && c.name.toLowerCase() === name.toLowerCase())
        channels = channels.concat([{ id: idOf(net, name), name: name, network: net, networkName: networkName(net),
                                      topic: d ? d.topic : "", people: d ? d.people : 0 }])
        changed()
    }
    function patchChannel(net, name, what) {
        channels = channels.map(c => c.id === idOf(net, name) ? Object.assign({}, c, what) : c)
        changed()
    }
    function addConversation(net, nick) {
        entry(net, nick)
        if (conversations.some(c => c.id === idOf(net, nick))) return false
        conversations = conversations.concat([{ id: idOf(net, nick), nick: nick, network: net,
                                                networkName: networkName(net), here: true }])
        changed()
        return true
    }
    function push(l, line) {
        if (line.id && l.ids[line.id]) return false
        if (line.id) l.ids[line.id] = true
        l.lines.push(line)
        if (line.from === me) l.read = l.lines.length      // one's own, from here or another device: read
        changed()
        return true
    }
    function message(e) {
        const person = !isChannel(e.target)
        if (person && addConversation(e.network, e.target)) cmd({ cmd: "talk", network: e.network, nick: e.target })
        // Their name as they write it now (#5199): the key is lower case, the name shown follows the person
        if (person && e.from === e.target && e.from !== me
                && conversations.some(c => c.id === idOf(e.network, e.target) && c.nick !== e.from)) {
            conversations = conversations.map(c => c.id === idOf(e.network, e.target) ? Object.assign({}, c, { nick: e.from }) : c)
            changed()
        }
        const l = entry(e.network, e.target)
        if (!person && !channels.some(c => c.id === idOf(e.network, e.target))) return
        const line = { from: e.from, text: e.text, time: e.time || new Date().toISOString(), kind: e.kind, id: e.id }
        if (push(l, line) && e.from !== me && e.kind !== "note" && e.text.trim()) arrived(idOf(e.network, e.target), e.from, e.text)
    }
    // The latest lines (back to the read marker, history.py), read up to the marker; the lines that came live meanwhile
    // kept after them, and the older pages scrolled to before (a reconnect's history) kept before them where they meet
    function history(e) {
        const l = entry(e.network, e.target)
        const ids = {}
        for (const m of e.lines) if (m.id) ids[m.id] = true
        const live = l.lines.filter(m => !m.id || !ids[m.id]).filter(m => !e.lines.length || m.time > e.lines[e.lines.length - 1].time)
        const meet = e.lines.length ? l.lines.findIndex(m => m.id && ids[m.id]) : -1
        const before = meet > 0 ? l.lines.slice(0, meet) : []
        // Read up to the marker; without one, up to what was seen here, and a channel just joined has nothing new
        const seenTo = l.read > 0 ? l.lines[l.read - 1].time : ""
        l.lines = before.concat(e.lines, live)
        l.ids = {}
        for (const m of l.lines) if (m.id) l.ids[m.id] = true
        // Where the next older page starts: the oldest time soju gave, shown or not (history.py's edge)
        if (!before.length) { l.more = !!e.more; l.edge = e.edge || "" }
        l.loading = false       // a page asked before a reconnect gets no answer
        l.marker = e.marker || (seenTo > l.marker ? seenTo : l.marker)
        l.read = e.marker || seenTo ? readUpTo(l) : isChannel(l.target) ? l.lines.length : 0
        changed()
    }
    // Scrolled to the top (#5234): the page before the oldest time soju gave, asked once at a time
    function loadOlder(id) {
        const l = log[id]
        if (!l || !l.more || l.loading) return
        const first = l.lines.find(m => m.id && m.time)
        const before = l.edge || (first ? first.time : "")
        if (!before) { l.more = false; changed(); return }
        l.loading = true
        changed()
        cmd({ cmd: "older", network: l.network, target: l.target, before: before })
    }
    // The page put before the lines; those already here (a burst sharing the oldest one's millisecond) go by their id.
    // A page that failed (error) leaves things as they were, to be asked again on the next scroll to the top
    function older(e) {
        const l = log[idOf(e.network, e.target)]
        if (!l || !l.loading) return
        l.loading = false
        if (e.error) { changed(); return }
        const added = e.lines.filter(m => !m.id || !l.ids[m.id])
        for (const m of added) if (m.id) l.ids[m.id] = true
        l.lines = added.concat(l.lines)
        // Every line added is older than where the user read to, so that place moves down by as many. Nothing read
        // and no marker: the older lines are new too; a marker older than every line: read up to it
        l.read = l.read > 0 ? l.read + added.length : l.marker ? readUpTo(l) : 0
        l.more = !!e.more
        l.edge = e.edge || l.edge
        changed()
    }
    // The open conversation's messages searched (#5534): soju's search over all it keeps, newest first (search.py).
    // found: the latest search's { id, text, lines, busy, error }; an answer to an earlier text is left out
    property var found: ({ id: "", text: "", lines: [], busy: false, error: "" })
    signal reached(string id, var hit)      // a hit is among the conversation's lines now: the view shows it
    property var reaching: ({})             // id → the hit whose lines are on their way
    function searchMessages(id, text) {
        const l = log[id], q = text.trim()
        if (!l || !q || demo) { found = { id: id, text: q, lines: l && q ? Found.local(l.lines, q) : [], busy: false, error: "" }; return }
        found = { id: id, text: q, lines: found.id === id ? found.lines : [], busy: true, error: "" }
        cmd({ cmd: "search", network: l.network, target: l.target, text: q })
    }
    // A hit picked: shown at once when its line is here; one older than them all comes with every line up to them
    function reach(id, hit) {
        const l = log[id]
        if (!l) return
        const first = l.lines.find(m => m.time)
        if (demo || hit.id && l.ids[hit.id] || first && hit.time >= first.time) { reached(id, hit); return }
        reaching[id] = hit
        l.loading = true        // no older page asked meanwhile: this one reaches further
        changed()
        cmd({ cmd: "around", network: l.network, target: l.target, time: hit.time, until: l.edge || (first ? first.time : "") })
    }
    // Put among the lines in time order (an older page may have come meanwhile); where the user read to stays on its line
    function around(e) {
        const id = idOf(e.network, e.target), l = log[id], hit = reaching[id]
        delete reaching[id]
        if (!l || !hit) return
        l.loading = false
        if (e.error) { changed(); failed("Couldn't show that message: " + e.error); return }
        const lastRead = l.read > 0 ? l.lines[l.read - 1] : null
        l.lines = Found.merge(e.lines, l.lines)
        for (const m of l.lines) if (m.id) l.ids[m.id] = true
        l.read = lastRead ? l.lines.indexOf(lastRead) + 1 : l.marker ? readUpTo(l) : 0
        if (!l.edge || e.edge < l.edge) { l.more = !!e.more; l.edge = e.edge || l.edge }
        changed()
        reached(id, hit)
    }

    // The read marker as it is now (the view keeps where the user left off on opening)
    function marker(id) { return log[id] ? log[id].marker : "" }
    function hasOlder(id) { return !!log[id] && log[id].more }
    function loadingOlder(id) { return !!log[id] && log[id].loading }
    function readUpTo(l) {
        let n = 0
        while (n < l.lines.length && l.lines[n].time <= l.marker) n++
        return n
    }

    // -- the interface
    function messages(id) { return log[id] ? log[id].lines : [] }
    function read(id) { return log[id] ? log[id].read : 0 }
    function seen(id) {
        const l = log[id]
        if (!l || l.read === l.lines.length) return
        l.read = l.lines.length
        // The marker is a time soju gave: a join or leave told here has this computer's clock, which may be ahead
        let last = ""
        for (let i = l.lines.length - 1; i >= 0 && !last; i--) if (l.lines[i].kind === "msg" || l.lines[i].kind === "action") last = l.lines[i].time
        if (last > l.marker) { l.marker = last; cmd({ cmd: "seen", network: l.network, target: l.target, time: last }) }
        changed()
    }
    function unread(id) {
        const l = log[id]
        return l ? l.lines.slice(l.read).filter(m => (m.kind === "msg" || m.kind === "action") && m.from !== me && m.text.trim()).length : 0
    }
    function mentions(id) {
        const l = log[id]
        if (!l) return 0
        if (!isChannel(l.target)) return unread(id)
        return l.lines.slice(l.read).filter(m => m.from !== me && named(m.text, l.network)).length
    }
    // One's name, or the other one a network has given (a name taken there, #5158)
    function named(text, net) {
        const n = net && nicks[net] ? nicks[net].nick : ""
        return Nick.names(text, me) || (n !== "" && n !== me && Nick.names(text, n))
    }

    function people(id) {
        const l = log[id]
        if (!l) return []
        // One's own row (self): one's lines come under me even where the network gives another name (#5158)
        const own = (nickOn(l.network) || {}).nick || me
        return l.names.map(n => ({ nick: n, here: l.away.indexOf(n) < 0, op: l.ops.indexOf(n) >= 0, voice: l.voices.indexOf(n) >= 0,
                                   self: n.toLowerCase() === own.toLowerCase(), was: (was[l.network] || {})[n.toLowerCase()] || [] }))
    }
    function person(nick, network) {
        const c = conversations.find(x => x.id === idOf(network, nick))
        if (c) return { nick: nick, here: c.here }
        const inChannel = channels.some(ch => ch.network === network && (log[ch.id].names || []).indexOf(nick) >= 0)
        return { nick: nick, here: inChannel }
    }

    function send(id, text) {
        const l = log[id]
        if (!l || !text.trim()) return
        if (demo) {
            // A command has no connection to go to: said where it was typed, as chatd says what it can't do
            // A bare /me says what it needs, as chatd does (#5207); // says a line that starts with /
            const bare = /^\/me\s*$/i.test(text)
            if (bare || /^\/(?!me\s|\/)/i.test(text)) {
                handle({ event: "failed", network: l.network, target: l.target,
                         why: bare ? "/me needs words: /me waves" : "The demo has no connection: " + text.split(/\s/)[0] + " goes nowhere" })
                return
            }
            const action = /^\/me\s/i.test(text)
            push(l, { from: me, text: action ? text.slice(4).trim() : text.startsWith("//") ? text.slice(1) : text,
                      time: new Date().toISOString(), kind: action ? "action" : "msg" })
            return
        }
        cmd({ cmd: "send", network: l.network, target: l.target, text: text })
    }
    // One is the channel's operator: its menus offer what an operator does (#5205)
    function meOp(id) { return people(id).some(p => p.self && p.op) }
    // A line a menu's row sends (Running.js), as one typed in the channel; the demo does it to its made-up channel
    function command(id, text) {
        const l = log[id]
        if (!l || !text) return
        if (!demo) { cmd({ cmd: "send", network: l.network, target: l.target, text: text }); return }
        const ch = channels.find(c => c.id === id) || {}
        const d = Running.demo({ ops: l.ops, voices: l.voices, names: l.names, modes: ch.modes, topic: ch.topic }, text, me)
        l.ops = d.ops; l.voices = d.voices; l.names = d.names
        if (d.note) push(l, { from: "", text: d.note, time: new Date().toISOString(), kind: "note" })
        patchChannel(l.network, l.target, { modes: d.modes, topic: d.topic, people: d.names.length })
    }
    function join(network, name) {
        addChannel(network, name)
        cmd({ cmd: "join", network: network, name: name })
        return idOf(network, name)
    }
    function leave(id) {
        const l = log[id]
        if (!l) return
        if (isChannel(l.target)) { cmd({ cmd: "part", network: l.network, name: l.target }); channels = channels.filter(c => c.id !== id) }
        else { cmd({ cmd: "close", network: l.network, nick: l.target }); conversations = conversations.filter(c => c.id !== id) }
        changed()
    }
    function talkTo(nick, network) {
        addConversation(network, nick)
        cmd({ cmd: "talk", network: network, nick: nick })
        return idOf(network, nick)
    }

    // Biggest first, at most 200: the directory has tens of thousands; an empty search lists the biggest. network: only
    // that one's (Other networks, #5197). A whole name to join or start is FindView's (ChannelName.js)
    function search(text, network) {
        const q = text.trim().toLowerCase().replace(/^#+/, "")
        const out = []
        const joined = (net, name) => channels.some(x => x.id === idOf(net, name))
        // #5179: a channel left could not be found again when the directory hasn't it (a new one such as #nightdrive,
        // under three people, or a network that didn't answer). The first start's channels are always found
        const listed = (net, name) => directory.some(c => c.network === net && c.name.toLowerCase() === name.toLowerCase())
        for (const s of suggested) {
            if (network && s.network !== network) continue
            if (listed(s.network, s.name) || q && s.name.toLowerCase().indexOf(q) < 0 && s.why.toLowerCase().indexOf(q) < 0) continue
            out.push({ network: s.network, networkName: networkName(s.network), name: s.name, topic: s.why, people: 0,
                       joined: joined(s.network, s.name) })
        }
        for (const c of directory) {
            if (network && c.network !== network) continue
            if (q && c.name.toLowerCase().indexOf(q) < 0 && c.topic.toLowerCase().indexOf(q) < 0) continue
            out.push({ network: c.network, networkName: networkName(c.network), name: c.name, topic: c.topic,
                       people: c.people, joined: channels.some(x => x.id === idOf(c.network, c.name)) })
            if (out.length >= 200) break
        }
        return out
    }
    function wantDirectory() { cmd({ cmd: "directory" }) }
    function suggestions() {
        return suggested.map(s => {
            const d = directory.find(c => c.network === s.network && c.name === s.name)
            return { network: s.network, networkName: networkName(s.network), name: s.name, why: s.why, picked: s.picked,
                     people: d ? d.people : 0 }
        })
    }
    function start(nick, picks) {
        me = nick
        for (const p of picks) addChannel(p.network, p.name)
        cmd({ cmd: "start", nick: nick, picks: picks.map(p => ({ network: p.network, name: p.name })) })
    }

    // The made-up world (Fake.js, through FakeChat), for pictures and a quick look: the connection stops, nothing is sent
    property Component fakeKind: Component { FakeChat {} }
    function showDemo(nick) {
        demo = true
        proc.running = false
        const f = fakeKind.createObject(root)
        f.demo(nick)
        const n = {}
        for (const k in Fake.NETWORKS) n[k] = { name: Fake.NETWORKS[k], address: "shown", about: Fake.ABOUT[k] || "", own: false }
        nets = n
        const made = {}
        for (const c of f.channels) {
            const l = f.log[c.id]
            made[c.id] = { network: c.network, target: c.name, lines: l.lines, read: l.read, marker: "", ids: {},
                           names: l.here.concat(l.away), away: l.away.slice(), ops: (l.ops || []).slice(),
                           voices: (l.voices || []).slice() }
        }
        for (const c of f.conversations) {
            const l = f.log[c.id]
            made[c.id] = { network: c.network, target: c.nick, lines: l.lines, read: l.read, marker: "", ids: {}, names: [], away: [], ops: [], voices: [] }
        }
        log = made
        directory = Fake.DIRECTORY
        const r = {}
        for (const k in Fake.NETWORKS) r[k] = Fake.REALNAMES
        realnames = r
        suggested = Fake.SUGGESTED
        me = nick
        channels = f.channels
        conversations = f.conversations
        loaded = true
        f.destroy()
        changed()
    }
}
