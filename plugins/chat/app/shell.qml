import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Running.js" as Running

// Chat (#5146, #5147): channels and conversations with one person in one window, made easy for someone who has never
// used IRC: no servers, no commands. The connection is IrcChat (#5149: soju on this computer, through
// ../backend/chatd.py); `chat demo` fills it with FakeChat's made-up world instead, for pictures (#5147). The sidebar on the left (ChatSidebar), the
// conversation open (ConversationView) or Find a channel (FindView) in the middle, who is here (PeoplePanel) on the
// right; the first start (Welcome) over them all, ⌘K's jump (JumpMenu) to any of them. In a narrow window they take turns (Panes.qml). The top right
// corner is kept for Claude's robot, and ⌘J for Claude, as in every app.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Chat"
        implicitWidth: 1280
        implicitHeight: 800
        color: c.bg
        // Closed is quit, as in every app (#5190): left running without a window, the next `chat` found no window to
        // bring forward and killed and started it again, a wait of seconds; and chatd kept notifying with Chat closed
        onClosed: win.quit()
        // The reading place written first (#5228): the window's last scroll may not be on the disk yet
        function quit() { conv.keepNow(); Qt.quit() }

        AppLook { id: c; compact: win.width < 900 }
        readonly property QtObject look: c
        IrcChat { id: chat; focused: win.active }
        Store { id: store; chat: chat }
        KeyHelp { id: keyHelp }
        Panes { id: panes; width: win.width; channel: store.channel !== null }

        // A line from someone in a conversation not open: told, with the way there
        Connections {
            target: chat
            function onArrived(id, from, text) {
                if (id === store.picked && store.view === "conv" && panes.main) return
                toast.show(from + ": " + text, { action: "Open", run: () => win.open(id, true) })
            }
            // A message not delivered, a channel not joined, the connection's state: said, and gone
            function onFailed(text) { toast.show(text) }
            function onOpened(id) { win.open(id, true) }
            function onReached(id, hit) { if (id === store.picked) conv.reveal(hit) }
            function onServerAdded(net) { findView.lookAt(net) }     // a server of one's own: its channels, a name to start
            // Removed from ⋯ (#5200); one that went by itself is said by its "Couldn't connect" already
            function onServerRemoved(net, name, why) { if (!why) toast.show("Removed " + name + " from your servers") }
            // Opened again: the keys to the sidebar (the first start's field isn't there to take them)
            function onLoadedChanged() { if (chat.started) win.toSide(); else welcome.focusNow() }
            // Connecting stays shown, turning, until the connection is there ("" then) or says why it isn't (#5190)
            function onStatusChanged() {
                if (chat.status) toast.show(chat.status, { busy: chat.statusBusy })
                else if (toast.busy) toast.hide()
            }
            // Asked for in ⋯ (#5158): shown in the toast a while, copied only on Copy, and out of the clipboard's history
            function onPasswordShown(network, account, password) {
                toast.show("Your password for " + account + " on " + chat.networkName(network) + ": " + password,
                           { action: "Copy", run: () => { clip.copy(password, true); toast.show("Copied the password") } })
            }
        }
        ClipCopy { id: clip }
        Connections {
            target: conv.nameCard
            function onCopyPassword(password) { clip.copy(password, true); toast.show("Copied the password") }
        }

        // The keys: in the sidebar (rows), in the field (writing), in the search (find)
        function toSide() { panes.go("side"); sideKeys.forceActiveFocus() }
        // The field at once where it shows already, so keys typed right after ⏎ aren't lost; else once it is laid out
        function toField() {
            panes.go("main")
            // Someone not here: no field to write in, the keys stay with the window's (Esc back, j k on)
            if (!conv.field.enabled) { sideKeys.forceActiveFocus(); return }
            if (conv.visible) conv.field.focusField()
            Qt.callLater(() => conv.field.focusField())
        }
        // Tab from the sidebar: what shows beside it, the conversation's field or a search's (#5667)
        function toMain() {
            if (store.view !== "conv") { panes.go("main"); (store.view === "find" ? findView : messageSearch).focusField() }
            else if (store.picked) toField()
        }
        // Ctrl ↑ ↓: the row before or after, the keys staying where they are, a field too
        function stepView(d) {
            store.pickAt(store.index < 0 ? 0 : store.index + d)
            // Someone not here has no field: it would take the keys with it
            if (store.view === "conv" && !conv.field.enabled) sideKeys.forceActiveFocus()
        }
        // What is written and not sent stays with its conversation
        property var drafts: ({})
        property string draftOf: ""
        // The first row open once soju has told the rows, as the window opens
        property bool firstPicked: false
        // A notification's Open (#5164) for a channel not told yet (the window just started): opened when it comes
        property string pendingOpen: ""
        function openConversation(network, target) {
            const id = chat.idOf(network, target)
            win.pendingOpen = ""
            if (store.rows.some(r => r.id === id)) { win.firstPicked = true; win.open(id, false) }
            else if (!chat.isChannel(target) && chat.loaded) { win.firstPicked = true; win.open(chat.talkTo(target, network), false) }
            else win.pendingOpen = network + "\n" + target
        }
        Connections {
            target: store
            function onRowsChanged() {
                if (win.pendingOpen) { const p = win.pendingOpen.split("\n"); win.openConversation(p[0], p[1]); return }
                if (win.firstPicked || !chat.started || store.picked || !store.rows.length) return
                win.firstPicked = true
                store.pickAt(0)
            }
            function onPickedChanged() {
                if (win.draftOf) win.drafts[win.draftOf] = conv.field.text
                win.draftOf = store.picked
                conv.field.text = win.drafts[store.picked] || ""
            }
        }
        function open(id, write) {
            store.pick(id)
            if (write || panes.onePane) toField()
            else panes.go("side")
        }
        function find() {
            store.view = "find"
            chat.wantDirectory()
            findView.reset()
            panes.go("main")
            Qt.callLater(findView.focusField)
        }
        // ⌘F in a channel or a conversation (#5534): its messages searched; with none open, Find a channel
        function searchMessages() {
            if (!store.picked) { find(); return }
            if (store.view !== "search") messageSearch.reset()       // ⌘F again: the field, its words kept
            store.view = "search"
            panes.go("main")
            Qt.callLater(messageSearch.focusField)
        }
        // A hit picked: the conversation, the message shown there once its lines are here (IrcChat.reach)
        function fromSearch(hit) {
            store.view = "conv"
            toField()
            chat.reach(store.picked, hit)
        }
        // Find a channel with a name in its search: ⌘K's name joined nowhere (#5208)
        function findText(text) { find(); findView.searchField.text = text; findView.current = findView.firstPick() }
        function fromFind() {
            store.view = "conv"
            if (panes.onePane || !store.picked) toSide(); else toField()
        }
        function joined(r) {
            const id = chat.join(r.network, r.name)
            store.pick(id)
            if (!r.joined) toast.show("Joined " + r.name + (store.shared(r.name) ? " on " + r.networkName : ""))
            toField()
        }
        function leave() {
            const row = store.rows[store.index]
            if (!row || store.view !== "conv") return
            const i = store.index
            const ch = chat.channels.find(x => x.id === row.id)
            const p = chat.conversations.find(x => x.id === row.id)
            chat.leave(row.id)
            store.gone(i)
            const back = () => { win.undo = null; store.pick(ch ? chat.join(ch.network, ch.name) : chat.talkTo(p.nick, p.network)) }
            win.undo = back
            toast.show(ch ? "Left " + ch.name : "Closed the conversation with " + p.nick, { action: "Undo", run: back })
        }
        // ⌘Z: the last leave taken back, not whatever the toast shows now (a message that came meanwhile)
        property var undo: null
        function talkTo(nick) {
            const net = store.channel ? store.channel.network : store.conversation ? store.conversation.network : "libera"
            if (nick === chat.me) return
            open(chat.talkTo(nick, net), true)
        }
        function people() {
            if (!store.channel) return
            if (!panes.wide) {
                panes.go(panes.people ? "main" : "people")
                if (panes.people) sideKeys.forceActiveFocus()      // the field may be out of sight now
                else win.toField()
                return
            }
            panes.peopleWanted = !panes.peopleWanted
        }
        // A conversation with one person has no people: one pane on them goes back to it
        Connections {
            target: store
            function onPickedChanged() { if (panes.at === "people" && !store.channel) panes.go("main") }
        }

        // A name clicked (in a line, in who is here): what can be done with that person
        // and what they say of themselves (their realname, #5220), asked for once if Chat hasn't it yet. One's own name:
        // one's own description, to change
        function nickMenu(anchor, nick) {
            const net = store.channel ? store.channel.network : store.conversation ? store.conversation.network : "libera"
            menu.search = false
            if (nick === chat.me) {
                menu.kind = "me"
                menu.about = chat.about
                menu.open(anchor, [{ text: chat.about ? "Change your description" : "Describe yourself",
                                     glyph: "pencil", act: "about" }])
                return
            }
            menu.kind = "nick"
            menu.nick = nick
            chat.wantRealnames(net, nick)
            menu.about = Qt.binding(() => (chat.revision, chat.realname(net, nick)))
            const here = chat.person(nick, net).here
            // An operator's rows (#5205), only for one: what /op, /voice and /kick do, behind clicks
            const ch = store.channel
            const them = ch ? chat.people(ch.id).find(p => p.nick === nick) || null : null
            menu.open(anchor, [
                { text: "Message", glyph: "message-circle", detail: here ? "" : "not here now", act: "message" },
                { text: "Mention in the channel", glyph: "at-sign", act: "mention" }]
                .concat(ch ? Running.personRows(chat.meOp(ch.id), them) : []))
        }
        // A name's operator row picked: sent at once, but a removal asks first, with room for a reason
        function runPerson(act, nick) {
            const ch = store.channel
            if (!ch) return
            if (act !== "kick") { chat.command(ch.id, Running.command(act, ch.name, nick)); return }
            opPrompt.okLabel = "Remove"
            opPrompt.ask("Remove " + nick + " from " + ch.name + "?", "",
                         reason => chat.command(ch.id, Running.command("kick", ch.name, nick, reason)), -1,
                         "A reason, if you like: everyone there sees it. They can join again.")
        }
        function invite() {
            const ch = store.channel
            if (!ch) return
            opPrompt.okLabel = "Invite"
            opPrompt.ask("Invite someone to " + ch.name, "",
                         name => {
                             const line = Running.command("invite", ch.name, "", name)
                             if (line) chat.command(ch.id, line)
                             else if (name) toast.show("A name has no spaces: invite one person at a time")
                         }, -1,
                         "Their name on " + chat.networkName(ch.network) + ": they're told, and can join even where the channel asks an invite")
        }
        // One's short description (#5220): IRC's realname, on every network, what /whois shows under one's name
        function askAbout() {
            opPrompt.okLabel = "Save"
            opPrompt.ask("Your description", chat.about, text => chat.setAbout(text), -1,
                         "A few words others see with your name, on every network: up to 50 letters. Empty: just your name.")
        }
        function rowMenu(anchor, id) {
            store.pick(id)
            menu.kind = "row"
            menu.search = false
            menu.open(anchor, [{ text: store.channel ? "Leave the channel" : "Close the conversation", glyph: "log-out", detail: "d", act: "leave" }])
        }
        // ⋯ at the conversation's top: how a conversation with one person looks, to compare the two
        function moreMenu(anchor) {
            menu.kind = "more"
            menu.search = false
            const rows = []
            if (store.isPerson) {
                rows.push({ text: "As bubbles", glyph: "message-circle", checked: store.personLook === "bubbles", act: "bubbles", section: "A conversation with one person" })
                rows.push({ text: "As a channel", glyph: "align-left", checked: store.personLook === "lines", act: "lines" })
            }
            // The password of a name Chat reserved there, only when asked (#5158)
            const net = store.channel ? store.channel.network : store.conversation ? store.conversation.network : ""
            const name = chat.nameOn ? chat.nameOn(net) : null
            // Mentions and private lines notify, here and on the phone, unless muted: on every computer (#5164)
            if (chat.isMuted && store.picked) {
                const m = chat.isMuted(store.picked)
                rows.push({ text: m ? "Unmute notifications" : "Mute notifications", glyph: m ? "bell" : "bell-off", act: "mute", line: rows.length > 0 })
            }
            // The topic, where one may set it (#5205): the channel's details open with its field
            if (store.channel && Running.canTopic(chat.meOp(store.channel.id), store.channel.modes))
                rows.push({ text: "Edit topic", glyph: "pencil", act: "topic", line: rows.length > 0 })
            if (name && name.reserved) rows.push({ text: "Show the password", glyph: "key-round", detail: chat.networkName(net), act: "password", net: net, line: rows.length > 0 })
            rows.push({ text: "Your description", glyph: "circle-user-round", detail: chat.about ? "" : "none", act: "about", line: rows.length > 0 })
            rows.push({ text: store.channel ? "Leave the channel" : "Close the conversation", glyph: "log-out", detail: "d", act: "leave", line: true })
            menu.open(anchor, rows)
        }

        IpcHandler {
            target: "chat"
            // Everything at once, as after a while of use: for the pictures and a quick look
            function demo(nick: string): void {
                if (!chat.demo) { store.picked = ""; chat.showDemo(nick || "aurora") }
                store.pickAt(0); win.toSide()
            }
            // A notification's Open (#5164): that channel or person, once Chat has it
            function conversation(network: string, target: string): void { win.openConversation(network, target) }
            function open(name: string): void {
                const id = store.rows.map(r => r.id).find(x => x.endsWith("/" + name.toLowerCase()))
                if (id) win.open(id, false)
            }
            function find(text: string): void { win.findText(text) }
            // ⌘F's search of the open conversation's messages (#5534), and a hit shown (its place in the list), for pictures
            function search(text: string): void { win.searchMessages(); messageSearch.searchField.text = text; chat.searchMessages(store.picked, text) }
            function hit(i: int): void { messageSearch.current = i; messageSearch.choose(i) }
            function jump(): void { jumpMenu.jump() }                      // ⌘K's menu (#5208), for pictures
            function networks(net: string): void { win.find(); if (net) findView.lookAt(net); else findView.choose(findView.count - 1) }
            function look(name: string): void { store.personLook = name }
            function people(shown: bool): void { panes.peopleWanted = shown }
            function peopleEnd(): void { peoplePanel.toEnd() }               // its list scrolled to the end (#5302), for pictures
            function info(shown: bool): void { conv.infoOpen = shown }       // a channel's details (#5182), for pictures
            // A name's menu (by the people panel, or the conversation where it is hidden) and the topic's field, for
            // pictures (#5205)
            function person(name: string): void { win.nickMenu(panes.people ? peoplePanel : conv, name) }
            function topic(): void { conv.editTopic() }
            // Words typed into the field at its cursor, as keys would (#5226): testwin's keys have no @ on a layout
            // where AltGr gives it
            function write(text: string): void { conv.field.write(text) }
            function describe(): void { win.askAbout() }                 // one's description's field (#5220)
            function pane(where: string): void { panes.go(where) }
            function nick(name: string): void { welcome.nickField.text = name }
            function places(): void { welcome.next() }
            function begin(): void { welcome.finish() }
            function join(network: string, name: string): void { win.joined({ network: network, name: name, joined: false, networkName: chat.networkName(network) }) }
            // The name card of the conversation open (#5158), for pictures: reserve (the email asked), type, submit, dismiss
            function name(action: string, value: string): void {
                const n = conv.nameCard
                if (action === "reserve") n.askEmail = true
                else if (action === "type") n.fieldText = value
                else if (action === "submit") n.submit()
                else if (action === "dismiss") chat.dismissName(n.network)
                else if (action === "note") chat.names = chat.patch(chat.names, n.network, Object.assign({}, chat.names[n.network], { note: value }))
                // The demo has no network to ask: a card in the state given (code, offer, done …), as it would be
                else if (action === "card") chat.names = chat.patch(chat.names, n.network, { state: value,
                    how: value === "browser" ? "browser" : "code", note: "",
                    nick: chat.me, email: chat.me + "@example.com", error: "", url: "", keyring: "saved",
                    password: value === "done" ? "q7Rw2mXc9LpT4vKz8NbY3hJd" : "",      // gitleaks:allow (made up, for the demo picture)
                    why: "So no one else can use it on " + chat.networkName(n.network) + " while you're away." })
            }
        }

        Shortcut { sequence: "Ctrl+Q"; onActivated: win.quit() }
        // In a channel or a conversation its messages (#5534); / and ⌘N stay Find a channel
        Shortcut { sequences: ["Ctrl+F", "Meta+F"]; enabled: chat.started; onActivated: { if (store.picked && store.view !== "find") win.searchMessages(); else win.find() } }
        Shortcut { sequences: ["Ctrl+N", "Meta+N"]; enabled: chat.started; onActivated: win.find() }
        // A switch to another channel or person by a few letters of its name, from anywhere (#5208)
        Shortcut { sequences: ["Ctrl+K", "Meta+K"]; enabled: chat.started && !jumpMenu.shown; onActivated: jumpMenu.jump() }

        // The keys of the sidebar's rows (and of the window while nothing else has them)
        Item {
            id: sideKeys
            property bool g: false        // gg: the first row
            Keys.onPressed: e => {
                const k = e.key, ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
                c.moved(e)
                sheet.pressed(e)
                if (e.accepted) return
                const gg = sideKeys.g; sideKeys.g = false
                const tab = k === Qt.Key_Tab || k === Qt.Key_Backtab
                // Any other key with ⌘ or Ctrl held isn't the letter's: ⌘J is kept for Claude, ⌘D would leave the channel
                if (ctrl && [Qt.Key_Up, Qt.Key_Down, Qt.Key_End, Qt.Key_Backspace, Qt.Key_Z].indexOf(k) < 0) return
                if (ctrl && (k === Qt.Key_Up || k === Qt.Key_Down)) { win.stepView(k === Qt.Key_Down ? 1 : -1); e.accepted = true; return }
                // The sidebar out of sight (one pane on a conversation, who is here in its place): its keys would act on
                // rows unseen, so only the way back and on
                if (!panes.side) {
                    if (k === Qt.Key_Escape && conv.leaveHit()) {}       // a message found shown: back to the end first
                    else if (k === Qt.Key_Escape || k === Qt.Key_Left || e.text === "h" || tab) { if (panes.people) win.people(); else win.toSide() }
                    else if (e.text === "w") win.people()
                    else if (k === Qt.Key_Return || k === Qt.Key_Enter || e.text === "l" || e.text === "o") win.toField()
                    else if (k === Qt.Key_PageDown) conv.scroll(1)
                    else if (k === Qt.Key_PageUp) conv.scroll(-1)
                    else if (k === Qt.Key_End) conv.toLatest()
                    else return
                    e.accepted = true
                    return
                }
                // ⌘End: the conversation's latest line (#5228); End alone is the sidebar's last row
                if (ctrl && k === Qt.Key_End) { conv.toLatest(); e.accepted = true; return }
                // One pane: j k move in the list without opening, as Notes'; wide, each opens as it goes
                if (k === Qt.Key_Down || k === Qt.Key_J) win.stepView(1)
                else if (k === Qt.Key_Up || k === Qt.Key_K) win.stepView(-1)
                else if (tab) win.toMain()
                else if (e.text === "g") { if (gg) store.pickAt(0); else sideKeys.g = true }
                else if (e.text === "G" || k === Qt.Key_End) store.pickAt(store.rows.length - 1)
                else if (k === Qt.Key_Home) store.pickAt(0)
                else if (k >= Qt.Key_1 && k <= Qt.Key_9) store.pickAt(k - Qt.Key_1)
                else if (k === Qt.Key_Return || k === Qt.Key_Enter || e.text === "l" || e.text === "o" || k === Qt.Key_Right) { if (store.picked) win.toField() }
                else if (e.text === "/" || e.text === "n") win.find()
                else if (e.text === "d" || k === Qt.Key_Delete || (k === Qt.Key_Backspace && ctrl)) { if (!e.isAutoRepeat) win.leave() }
                else if (k === Qt.Key_Z && ctrl) { if (win.undo) win.undo() }
                else if (k === Qt.Key_Escape && conv.leaveHit()) {}
                else if (e.text === "w") win.people()
                else if (k === Qt.Key_PageDown) conv.scroll(1)
                else if (k === Qt.Key_PageUp) conv.scroll(-1)
                else return
                e.accepted = true
            }
        }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            visible: chat.started
            AppPointer { c: win.look }

            ChatSidebar {
                id: sidebar
                visible: panes.side
                Layout.preferredWidth: panes.onePane ? -1 : win.width < 1000 ? 220 : 250
                Layout.fillWidth: panes.onePane
                Layout.fillHeight: true
                z: 1
                c: win.look
                store: store
                chat: chat
                active: sideKeys.activeFocus
                onePane: panes.onePane
                onOpened: id => win.open(id, true)
                onFind: win.find()
                onRowMenu: (anchor, id) => win.rowMenu(anchor, id)
            }
            Item {
                visible: panes.main
                Layout.fillWidth: true
                Layout.fillHeight: true
                ConversationView {
                    id: conv
                    anchors.fill: parent
                    visible: store.view === "conv" && store.picked !== ""
                    c: win.look
                    store: store
                    chat: chat
                    onePane: panes.onePane
                    peopleShown: panes.people
                    linkMenu: linkMenu
                    onBack: win.toSide()
                    onPeopleToggled: win.people()
                    onNickClicked: (anchor, nick) => win.nickMenu(anchor, nick)
                    onMore: anchor => win.moreMenu(anchor)
                    // /help: the key sheet, its commands in plain words (#5205); any key closes it, as ? does
                    onHelp: { sheet.shown = true; sideKeys.forceActiveFocus() }
                    onInvite: win.invite()
                    field.keyFilter: e => {
                        // A message found shown (#5534): Esc takes the conversation back to its end first
                        if (e.key === Qt.Key_Escape) { if (!conv.leaveHit()) win.toSide(); e.accepted = true }
                        // A message has no tabs: Tab goes to the sidebar, as in every app (the names @ offers take theirs first)
                        else if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) { win.toSide(); e.accepted = true }
                        else if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier) && (e.key === Qt.Key_Up || e.key === Qt.Key_Down)) {
                            win.stepView(e.key === Qt.Key_Down ? 1 : -1); e.accepted = true
                        }
                        else if (e.key === Qt.Key_PageDown) { conv.scroll(1); e.accepted = true }
                        else if (e.key === Qt.Key_PageUp) { conv.scroll(-1); e.accepted = true }
                        // The latest line (#5228): End with nothing written, ⌘End always (End moves in what is written)
                        else if (e.key === Qt.Key_End && (conv.field.text === "" || e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))) {
                            conv.toLatest(); e.accepted = true
                        }
                    }
                }
                FindView {
                    id: findView
                    anchors.fill: parent
                    visible: store.view === "find"
                    c: win.look
                    chat: chat
                    onePane: panes.onePane
                    onPicked: r => win.joined(r)
                    onAddServer: serverPrompt.ask("A server of your own", "", address => {
                        if (address) chat.addServer(address)
                    }, -1, "For a place on none of these networks: its address, as irc.example.org or irc.example.org:6697 (over TLS)")
                    onServerMenu: (anchor, net) => {
                        menu.kind = "server"
                        menu.search = false
                        menu.open(anchor, [{ text: "Remove the server", glyph: "trash-2", detail: "d", act: "unserver", net: net }])
                    }
                    onRemoveServer: net => chat.removeServer(net)
                    onAside: win.toSide()
                    onBack: win.fromFind()
                }
                MessageSearch {
                    id: messageSearch
                    anchors.fill: parent
                    visible: store.view === "search"
                    c: win.look
                    chat: chat
                    store: store
                    onePane: panes.onePane
                    onPicked: hit => win.fromSearch(hit)
                    onAside: win.toSide()
                    onBack: { store.view = "conv"; win.toField() }
                }
                AppEmpty {
                    anchors.centerIn: parent
                    visible: store.view === "conv" && store.picked === ""
                    c: win.look
                    title: "No conversation open"
                    text: "Find a channel with / and join it, or click a name in a channel to message that person."
                }
            }
            PeoplePanel {
                id: peoplePanel
                visible: panes.people
                Layout.preferredWidth: panes.onePane ? -1 : 230
                Layout.fillWidth: panes.onePane
                Layout.fillHeight: true
                c: win.look
                chat: chat
                channelId: store.channel ? store.channel.id : ""
                total: store.channel ? store.channel.people : 0
                onePane: panes.onePane
                listBottom: sidebar.bottomMargin
                onClosed: win.people()
                onNickClicked: (anchor, nick) => win.nickMenu(anchor, nick)
            }
        }

        Welcome {
            id: welcome
            anchors.fill: parent
            visible: chat.loaded && !chat.started
            c: win.look
            chat: chat
            onDone: (nick, picks) => {
                chat.start(nick, picks)
                store.pickAt(0)
                if (store.picked) win.open(store.picked, false)
                win.toSide()
            }
        }

        AppMenu {
            id: menu
            property string kind: ""
            property string nick: ""
            c: win.look
            onPicked: item => {
                if (item.act === "message") win.talkTo(nick)
                else if (item.act === "mention") { conv.field.mention(nick); win.toField() }
                else if (item.act === "leave") win.leave()
                else if (item.act === "password") chat.showPassword(item.net)
                else if (item.act === "mute") chat.mute(store.picked, !chat.isMuted(store.picked))
                else if (item.act === "bubbles" || item.act === "lines") store.personLook = item.act
                else if (item.act === "unserver") chat.removeServer(item.net)
                else if (item.act === "topic") conv.editTopic()
                else if (item.act === "about") win.askAbout()
                else if (["op", "deop", "voice", "devoice", "kick"].indexOf(item.act) >= 0) win.runPerson(item.act, nick)
            }
            // The keys back to the window's, unless a pick has put them in the field (picked comes after closed)
            onClosed: Qt.callLater(() => {
                about = ""
                if (kind === "server") findView.focusField()
                else if (!conv.field.typing && !opPrompt.visible && !conv.infoOpen) sideKeys.forceActiveFocus()
            })
        }
        JumpMenu {
            id: jumpMenu
            c: win.look; chat: chat; store: store
            onPicked: id => win.open(id, true)
            onFind: text => win.findText(text)
        }
        // An operator's question (#5205): a removal's reason, an invite's name
        AppPrompt { id: opPrompt; behind: content; c: win.look; onClosed: win.toField() }
        AppPrompt { id: serverPrompt; behind: content; c: win.look; okLabel: "Add"; onClosed: findView.focusField() }
        AppLinkMenu { id: linkMenu; c: win.look; onCopied: toast.show("Copied the address") }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }

        Component.onCompleted: Qt.callLater(welcome.focusNow)
    }

    // Over a reload (a change to the app's QML): the conversation open and its look; the made-up world as it was. The
    // real one comes back from soju by itself (chatd runs anew), the row open once it is there again.
    AppKeep {
        name: "chat"
        state: ({ demo: chat.demo, me: chat.me, picked: store.picked, look: store.personLook })
        onLoaded: k => {
            if (!k) return
            store.personLook = k.look || "bubbles"
            if (k.demo && k.me) chat.showDemo(k.me)
            if (k.picked) store.pick(k.picked)
            win.toSide()
        }
    }
    AppReload {}
}
