import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "kit/SharedKeys.js" as Shared

// Nightdrive Contacts: the accounts and groups, the contact list and the open card, over the vCards the sync keeps in
// ~/.local/share/contacts (lib/cards.py reads them).
ShellRoot {
    id: shell
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        // Dictation in the middle of a sentence reads the text before the cursor here (kit/AppDictation.qml, #3813)
        AppDictation { ipc: true }
        title: "Contacts"
        implicitWidth: 1200
        implicitHeight: 820
        color: c.bg
        // Closing the window (⌘W) quits Contacts, as Mail: a process left without its window would only look open
        onClosed: keep.quit()

        AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as Tasks' (#3977)
        readonly property QtObject look: c

        // `contacts sync` asks for a reload once it has fetched
        IpcHandler {
            target: "contacts"
            function refresh(): void { win.load() }
            // Settings › Apps › Contacts (`contacts settings`)
            function openSettings(): void { win.showSettings = true }
            // All contacts, searched (`contacts search TEXT`)
            function create(): void { win.newContact() }
            // A new contact with a name and an address in it (`contacts new NAME EMAIL`: Mail's Add to contacts)
            function createWith(name: string, email: string): void { if (win.loaded) win.newContact(name, email); else win.newNext = { name: name, email: email } }
            function edit(): void { win.edit() }
            function search(text: string): void { win.source = 0; searchField.text = text; win.filter(""); list.forceActiveFocus() }
            // One person's card (`contacts show WHO`: the launcher's Open in Contacts, Mail's sender), once the list is read
            function card(who: string): void { if (win.loaded) win.showWho(who); else win.showNext = who }
        }

        readonly property int headerHeight: 22  // the sidebar's title line and the list's search line, as Mail's
        readonly property int headerGap: 30     // from them to the first row
        readonly property int arrowStep: 80     // px an arrow key scrolls the card
        readonly property string helper: Quickshell.shellDir + "/../lib/cards.py"
        readonly property string command: Quickshell.shellDir + "/../bin/contacts"

        property var accounts: []           // [{ id, name, count }]
        property var groups: []             // [{ id, account, name, members: [uid] }]
        property var everyone: []           // every account's cards, by name (cards.py list)
        property var people: []             // the same with one person's cards in several accounts as one (All contacts)
        property string sortBy: "first"      // the list's order, Settings' (lib/settings.py): "first" or "last" name
        property bool loaded: false
        // The sidebar's rows: All, each account (with more than one), then the groups
        readonly property var sources: {
            const rows = [{ kind: "all", name: "All contacts", glyph: "users", count: people.length }]
            if (accounts.length > 1)
                for (const a of accounts) rows.push({ kind: "account", id: a.id, name: a.name, glyph: "cloud", count: a.count })
            for (const g of groups) rows.push({ kind: "group", id: g.id, name: g.name, glyph: "tag", members: g.members, account: g.account, count: g.members.length })
            return rows
        }
        property int source: 0
        property var shown: []              // the contacts of the source, narrowed by the search
        property int current: -1
        readonly property var contact: shown[current] || null

        function load() {
            loader.running = true
        }
        Process {
            id: loader
            command: ["python3", win.helper, "list"]
            stdout: StdioCollector {
                onStreamFinished: {
                    let d
                    try { d = JSON.parse(text) } catch (e) { console.warn("cards.py list: " + e); return }
                    const keep = win.keepNext || (win.contact ? win.contact.id : "")
                    win.keepNext = ""
                    win.accounts = d.accounts
                    win.groups = d.groups
                    win.sortBy = d.sortBy || "first"
                    // The letter from what the list is ordered by: Virtanen's V when it goes by last name
                    const add = x => Object.assign(x, { letter: win.letter(x.sort || x.name), haystack: win.haystack(x) })
                    win.everyone = d.contacts.map(add)
                    win.people = d.people.map(add)
                    win.loaded = true
                    win.source = Math.min(win.source, win.sources.length - 1)
                    win.filter(keep)
                    if (win.showNext) { win.showWho(win.showNext); win.showNext = "" }
                    if (win.newNext) { win.newContact(win.newNext.name, win.newNext.email); win.newNext = null }
                }
            }
        }
        Component.onCompleted: { load(); list.forceActiveFocus() }

        // The list's section letter: A–Z, Å Ä Ö, and # for the rest
        function letter(name) {
            const ch = (name || "").charAt(0).toUpperCase()
            return /[A-ZÅÄÖÜ]/.test(ch) ? ch : "#"
        }
        // What the search looks in: names, company, addresses, and the numbers without their spaces
        function haystack(x) {
            return [x.name, x.nickname, x.org, x.title].concat(x.emails.map(e => e.value))
                .concat(x.phones.map(p => p.value.replace(/[\s\-()]/g, ""))).join("\n").toLowerCase()
        }

        // A number is looked for without its spaces and leading 0, so 040 123 finds +358 40 123 too
        function needle(w) { return /^\+?[\d\-]+$/.test(w) ? w.replace(/-/g, "").replace(/^0+/, "") : w }
        // keep: the contact to stay on (by id), when it is still there
        function filter(keep) {
            const s = sources[source] || sources[0]
            let list = s.kind === "all" ? people : everyone
            if (s.kind === "account") list = list.filter(x => x.account === s.id)
            else if (s.kind === "group") list = list.filter(x => x.account === s.account && s.members.indexOf(x.uid) >= 0)
            const words = searchField.text.trim().toLowerCase().split(/\s+/).filter(w => w !== "")
            if (words.length)
                list = list.filter(x => words.every(w => x.haystack.indexOf(win.needle(w)) >= 0))
            shown = list
            const i = keep ? list.findIndex(x => x.id === keep || (x.ids || []).indexOf(keep) >= 0) : -1
            current = i >= 0 ? i : list.length ? 0 : -1
            list.length && listView.positionViewAtIndex(current, ListView.Contain)
        }
        // WHO: a card's id, an email address or a number (its last 9 digits, as cards.py's people() matches them)
        property string showNext: ""
        property var newNext: null          // createWith's, likewise
        function showWho(who) {
            const w = who.trim().toLowerCase(), digits = w.replace(/\D/g, "").slice(-9)
            const isNumber = /^\+?[\d\s\-()]+$/.test(w) && digits.length >= 5
            const p = people.find(x => (x.ids || [x.id]).indexOf(who) >= 0)
                || people.find(x => x.emails.some(e => e.value.toLowerCase() === w))
                || (isNumber ? people.find(x => x.phones.some(n => n.value.replace(/\D/g, "").slice(-9) === digits)) : null)
            if (editing) return
            showSettings = false
            source = 0; searchField.text = ""
            if (!p) { filter(""); say("Not in your contacts: " + who); list.forceActiveFocus(); return }
            filter(p.id)
            if (onePane) openCard(); else { card.contentY = 0; list.forceActiveFocus() }
        }
        // stay: picked from the keyboard in the sidebar (Panes.qml), which keeps it; a click goes back to the list
        function pickSource(i, stay) {
            if (i < 0 || i >= sources.length) return
            source = i; searchField.text = ""; filter("")
            cardOpen = false        // in one pane its list shows, not the card of the one before with the keys behind it
            if (!stay) panes.pane = "list"
            list.forceActiveFocus()
        }
        readonly property QtObject panes: Panes { win: win; list: list; card: card }
        // The contact the pointer last moved onto, else on from the one picked (AppLook.stepFrom, #4155)
        function move(d) {
            if (!shown.length) return
            current = Math.max(0, Math.min(shown.length - 1, c.stepFrom(listView, current, d)))
            listView.positionViewAtIndex(current, ListView.Contain)
            card.contentY = 0
        }
        function scrollCard(dy) {
            card.cancelFlick()
            card.contentY = Math.max(0, Math.min(card.contentHeight - card.height, card.contentY + dy))
        }

        // A line of the card's buttons, under the pointer: an address can be written to or copied, a link opened or
        // copied, the rest copied. A click on the line does the first.
        Process { id: copier }
        function lineActions(kind) {
            const copy = { id: "copy", glyph: "copy", tip: "Copy" }
            if (kind === "email") return [{ id: "write", glyph: "send", tip: "New email" }, copy]
            if (kind === "url") return [{ id: "open", glyph: "external-link", tip: "Open" }, copy]
            return kind === "birthday" ? [] : [copy]
        }
        function use(action, value) {
            if (action === "write") Qt.openUrlExternally("mailto:" + value)
            else if (action === "open") openUrl(value.trim())
            else if (action === "copy") { copier.command = ["wl-copy", value]; copier.running = true; say("Copied: " + value.replace(/\n/g, ", ")) }
        }
        // A card's web address opens on the web or as a new email, as a link in Mail does: a card can come from anyone
        // (a shared or synced vCard), and any other scheme (file:, smb:, an app's own) would open something on this
        // computer at its word. One without a scheme is a site ("example.com", "example.com:8080/x").
        function openUrl(url) {
            if (/^(https?:\/\/|mailto:)/i.test(url)) Qt.openUrlExternally(url)
            else if (/^[a-z][a-z0-9+.-]*:(?!\d)/i.test(url)) say("Only web and email links open from a card")
            else Qt.openUrlExternally("https://" + url)
        }
        // w and Send email: a new email in the email app (Settings › Apps › Default apps), straight to a single address,
        // else from the card's menu of them (opening the card first in one pane)
        function write() {
            if (!contact || !contact.emails.length) return
            if (contact.emails.length === 1) { use("write", contact.emails[0].value); return }
            if (onePane && !cardOpen) openCard()
            card.chooseEmail()
        }
        // The birthday on the card, the region's way: "3 May 1980", "May 3, 1980"; without the year "3 May", "May 3"
        // (the region's medium date, its year left out). cards.py has YYYY-MM-DD or --MM-DD
        function when(b) {
            const m = b.match(/^(\d{4}|-)-(\d{2})-(\d{2})$/) || b.match(/^--()(\d{2})-(\d{2})$/)
            if (!m) return b
            if (/^\d{4}$/.test(m[1])) return Regional.format(b, "medium")
            return Regional.format("2000-" + m[2] + "-" + m[3], Regional.region.medium.replace(/,? *y+/, ""))
        }

        // What just happened, in the kit's toast at the top of the window (a line under the list went unnoticed);
        // sticky: it stays until the next one (a sync, which tells when it's done)
        function say(t, sticky) { toast.show(t, { sticky: sticky }) }

        // Without an account yet, Contacts offers to set one up (setupPanel), and looks again now and then, so the
        // contacts show once the setup's first sync has fetched them
        readonly property bool needsAccount: loaded && accounts.length === 0
        property bool setupDismissed: false     // Not now: for this run; Settings' Add an account offers it again
        readonly property bool offerSetup: needsAccount && !setupDismissed
        onOfferSetupChanged: if (offerSetup) setupPanel.forceActiveFocus(); else list.forceActiveFocus()
        Timer { interval: 15000; running: win.needsAccount; repeat: true; onTriggered: win.load() }
        property bool setupStarted: false
        Process { id: setupRun; command: [win.command, "setup"] }
        function startSetup() { setupStarted = true; setupDismissed = false; setupRun.running = true }

        // Editing (ContactEditor, saved by Store): ⌘E or e edits the open contact, n or ⌘N makes a new one, d or Delete deletes it
        property bool editing: false
        property string keepNext: ""        // the contact to open once the list is read again: the one just saved
        readonly property alias store: store
        readonly property alias confirm: confirm
        // The open contact's cards: one, or one per account for a person in All contacts
        function cardsOf(x) {
            if (!x) return []
            return (x.ids || [x.id]).map(i => everyone.find(y => y.id === i)).filter(y => y)
        }
        function edit() {
            const cards = cardsOf(contact)
            if (editing || !cards.length) return
            editing = true
            editor.openCards(cards)
        }
        // name, email: filled in already (`contacts new`)
        function newContact(name, email) {
            if (editing || !accounts.length) return
            // In the account (or its group) the sidebar is on, else the first one
            const s = sources[source] || {}
            showSettings = false
            editing = true
            editor.openNew(s.kind === "account" ? s.id : s.kind === "group" ? s.account : accounts[0].id, name || "", email || "")
        }
        function endEdit() {
            editing = false
            if (onePane && contact) openCard(); else list.forceActiveFocus()
        }
        function saved(id) { keepNext = id; load(); endEdit() }
        function failed(message) { editor.error = message }
        function askDelete() {
            const cards = cardsOf(contact)
            if (!cards.length) return
            const names = cards.map(x => store.accountName(x.account))
            confirm.ask("Delete " + contact.name + "?",
                        "From " + names.join(" and ") + ", and from the phones and computers that share " + (names.length > 1 ? "them." : "it."),
                        "Delete", "trash-2", () => {
                            // The list stays where it was: on the next one (or the one before, at the end)
                            const next = win.shown[win.current + 1] || win.shown[win.current - 1]
                            win.keepNext = next ? next.id : ""
                            win.editing = false
                            win.store.remove(cards.map(x => x.id))
                        })
        }
        Shortcut { sequences: ["Ctrl+N", "Meta+N"]; onActivated: win.newContact() }
        Shortcut { sequences: ["Ctrl+E", "Meta+E"]; onActivated: win.edit() }

        Shortcut { sequences: ["/", "Ctrl+F"]; onActivated: searchField.forceActiveFocus() }
        Shortcut { sequence: "Ctrl+R"; onActivated: win.load() }
        Shortcut { sequences: ["Ctrl+,", "Meta+,"]; onActivated: win.showSettings = !win.showSettings }
        Shortcut { sequence: "Ctrl+Q"; onActivated: keep.quit() }
        Shortcut { sequences: ["Ctrl+B", "Meta+B"]; onActivated: win.sidebarChoice = !win.sidebarShown }

        // Narrow windows: the sidebar hides below sidebarMin (⌘B shows it all the same), and below twoPanes the list and
        // the card take turns: Enter or a click opens the card, Esc or ← goes back to the list
        readonly property int sidebarMin: 820
        readonly property int twoPanes: 640
        property var sidebarChoice: null    // ⌘B's, over what the width says
        readonly property bool sidebarShown: sidebarChoice !== null ? sidebarChoice : width >= sidebarMin
        readonly property bool onePane: width < twoPanes
        property bool cardOpen: false       // in one pane: the card shows instead of the list
        function openCard() { if (onePane && contact) { cardOpen = true; card.contentY = 0; card.forceActiveFocus() } }
        function closeCard() { cardOpen = false; list.forceActiveFocus() }
        onOnePaneChanged: if (!onePane && cardOpen) closeCard()

        RowLayout {
            id: content          // what a panel turns off while it shows (AppPanel.behind)
            anchors.fill: parent
            Keys.onPressed: e => sheet.pressed(e)
            AppPointer { c: win.look }      // the pointer hides the keys' frame
            spacing: 0

            AppSidebar {
                Layout.preferredWidth: win.width < 900 ? 168 : 208
                visible: win.sidebarShown
                c: win.look
                title: "Contacts"
                headerHeight: 2 * 18 + win.headerHeight
                // The logo as Tasks' and Calendar's (#3977): 19 px, its top 2 px over the page's line, the rows as there
                titleSize: 19
                titleY: c.top - (c.compact ? 0 : 2) - 2
                FontMetrics { id: name17; font.family: win.look.mono; font.pixelSize: 17; font.weight: Font.Bold }
                contentTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)
                bottomMargin: 24
                Repeater {
                    model: win.sources
                    delegate: AppNavRow {
                        required property var modelData
                        required property int index
                        // A line between the accounts and the groups
                        Layout.topMargin: modelData.kind === "group" && (index === 0 || win.sources[index - 1].kind !== "group") ? 14 : 0
                        c: win.look
                        glyph: modelData.glyph
                        label: modelData.name
                        count: modelData.count
                        selected: index === win.source
                        active: win.panes.at === "sources" && list.activeFocus     // Tab's (Panes.qml)
                        onClicked: win.pickSource(index)
                    }
                }
                Item { Layout.fillHeight: true }
            }

            // The list (the whole window's width in one pane)
            Rectangle {
                Layout.preferredWidth: Math.max(250, Math.min(340, win.width * 0.3 - 30))
                Layout.fillWidth: win.onePane
                Layout.fillHeight: true
                visible: !(win.onePane && (win.cardOpen || win.editing))
                color: "transparent"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 0
                    // The search, and the new contact's button at its end
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.leftMargin: 28
                        Layout.rightMargin: 14
                        // Calendar's header room (#3977): the search's words level with the sidebar's logo (Jari)
                        Layout.topMargin: c.top - (c.compact ? 0 : 2) - 7  // the sidebar's logo's titleY - 5
                        Layout.preferredHeight: 36
                        spacing: 8
                        AppSearchField {
                            id: searchField
                            Layout.fillWidth: true
                            Layout.preferredHeight: 36
                            c: win.look
                            pixelSize: Theme.size.text
                            placeholder: "Search names, numbers, addresses"
                            onEdited: win.filter(win.contact ? win.contact.id : "")
                            onEscapePressed: { text = ""; win.filter(win.contact ? win.contact.id : ""); list.forceActiveFocus() }
                            onReturnPressed: list.forceActiveFocus()
                            onDownPressed: list.forceActiveFocus()
                        }
                        AppHeaderButton {
                            // One pane only: else New contact is the card's button at the top right (#3977)
                            visible: win.accounts.length > 0 && win.onePane
                            c: win.look
                            glyph: "user-plus"; glyphColor: c.dim; hoverColor: c.sel
                            tip: "New contact"; keys: "n  ⌘N"
                            onClicked: win.newContact()
                        }
                    }
                    // No line under the search (#3977, as Calendar's and Tasks')
                    Item { Layout.fillWidth: true; Layout.preferredHeight: 4 }      // the list close under it (Jari)
                    FocusScope {
                        id: list
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Keys.onPressed: e => {
                            const k = e.key
                            win.look.moved(e)              // Tab and the arrows show the keys' frame (AppPointer)
                            if (win.cheats && k !== Qt.Key_Question && sheet.modifierKeys.indexOf(k) < 0) win.cheats = false
                            if (win.panes.pressed(e)) { e.accepted = true; return }
                            const ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
                            if (ctrl && k === Qt.Key_Down) win.pickSource(win.source + 1)
                            else if (ctrl && k === Qt.Key_Up) win.pickSource(win.source - 1)
                            // A letter with ⌘ or Ctrl held isn't the bare letter's: ⌘J went to the next contact
                            else if (ctrl && k >= Qt.Key_A && k <= Qt.Key_Z) return
                            else if (k === Qt.Key_Down || k === Qt.Key_J) win.move(1)
                            else if (k === Qt.Key_Up || k === Qt.Key_K) win.move(-1)
                            else if (k === Qt.Key_PageDown) win.move(10)
                            else if (k === Qt.Key_PageUp) win.move(-10)
                            else if (k === Qt.Key_Home) win.move(-win.shown.length)
                            else if (k === Qt.Key_End) win.move(win.shown.length)
                            else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Right || k === Qt.Key_L || k === Qt.Key_O) { if (win.onePane) win.openCard(); else win.panes.toCard() }
                            else if (k === Qt.Key_Space) win.scrollCard((e.modifiers & Qt.ShiftModifier ? -1 : 1) * (card.height - 80))
                            else if (k === Qt.Key_Escape && searchField.text !== "") { searchField.text = ""; win.filter(win.contact ? win.contact.id : "") }
                            else if (k === Qt.Key_Question) win.cheats = !win.cheats
                            else if (k === Qt.Key_E) win.edit()
                            else if (k === Qt.Key_W) win.write()
                            else if (k === Qt.Key_Delete || k === Qt.Key_Backspace || k === Qt.Key_D) win.askDelete()
                            else if (k === Qt.Key_N) win.newContact()
                            else if (k >= Qt.Key_1 && k <= Qt.Key_9 && !ctrl) win.pickSource(k - Qt.Key_1)
                            else return
                            e.accepted = true
                        }
                        focus: true
                        ListView {
                            id: listView
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            clip: true
                            model: win.shown
                            currentIndex: win.current
                            boundsBehavior: Flickable.StopAtBounds
                            highlightMoveDuration: 0
                            TouchScroll { view: listView }
                            spacing: 2
                            topMargin: 4
                            bottomMargin: 12
                            section.property: "letter"
                            section.delegate: Text {
                                required property string section
                                textFormat: Text.PlainText
                                leftPadding: 16; topPadding: 10; bottomPadding: 4
                                text: section; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.medium
                            }
                            delegate: AppRow {
                                id: row
                                required property var modelData
                                required property int index
                                implicitHeight: 52
                                c: win.look
                                selected: index === win.current
                                active: list.activeFocus && win.panes.at === "list"     // the kit's frame while the keys are here
                                TapHandler { onTapped: { win.current = row.index; card.contentY = 0; win.panes.toList(); win.openCard() } }
                                Avatar {
                                    id: face
                                    anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter
                                    c: win.look; size: 30; person: row.modelData
                                }
                                Column {
                                    anchors.left: face.right; anchors.leftMargin: 12
                                    anchors.right: parent.right; anchors.rightMargin: 16
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: 3
                                    Text {
                                        textFormat: Text.PlainText
                                        width: parent.width; elide: Text.ElideRight
                                        text: row.modelData.name
                                        font.family: c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium; color: c.title
                                    }
                                    Text {
                                        textFormat: Text.PlainText
                                        visible: text !== ""
                                        width: parent.width; elide: Text.ElideRight
                                        text: row.modelData.org
                                        font.family: c.font; font.pixelSize: Theme.size.body; color: c.dim
                                    }
                                }
                            }
                            Text {
                                visible: win.loaded && win.shown.length === 0 && !win.offerSetup
                                anchors.centerIn: parent
                                // Set up put aside with Not now: where it is still
                                text: win.needsAccount ? "No account yet: Settings (⌘,) adds one" : searchField.text ? "No one found" : "No contacts here"
                                color: c.faint; font.family: c.font; font.pixelSize: Theme.size.small
                            }
                        }
                    }
                }
                Rectangle { visible: !win.onePane; anchors.right: parent.right; width: 1; height: parent.height; color: c.divider }
            }

            // The open card, or the editor in its place
            ContactCard {
                id: card
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: (!win.onePane || win.cardOpen) && !win.editing
                app: win
                c: win.look
                onEdit: win.edit()
            }
            ContactEditor {
                id: editor
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: win.editing
                app: win
                c: win.look
                onDone: win.endEdit()
            }
        }

        // Contacts' first start, before an account (SetupPanel): ⏎ opens Claude in a terminal, Esc puts it aside
        SetupPanel {
            id: setupPanel
            behind: content
            app: win
            c: win.look
        }

        // Settings (⌘,): the accounts, Sync now, Add an account (SettingsPanel)
        property bool showSettings: false
        onShowSettingsChanged: if (showSettings) settings.open(); else if (settings.visible) settings.close()
        SettingsPanel {
            behind: content
            id: settings
            app: win
            c: win.look
            onClosed: { win.showSettings = false; if (win.editing) editor.forceActiveFocus(); else list.forceActiveFocus() }
        }

        Store { id: store; app: win }
        // A question before what can't be undone (deleting a contact, leaving the editor without saving): the kit's
        // AppConfirm, ⏎ does it, Esc or a click outside doesn't. ask() shows it; the keys go back to the editor or list
        AppConfirm {
            behind: content
            id: confirm
            c: win.look
            visible: false
            property var onYes: null
            function ask(question, detail, action, glyph, yes) {
                confirm.question = question; confirm.detail = detail; confirm.action = action; confirm.glyph = glyph
                onYes = yes
                visible = true
            }
            onAnswered: ok => {
                visible = false
                const f = onYes
                onYes = null
                if (win.editing) editor.forceActiveFocus(); else list.forceActiveFocus()
                if (ok && f) f()
            }
        }

        property alias cheats: sheet.shown
        function sheetKey(e) { sheet.pressed(e) }      // for the card's keys (ContactCard)
        KeySheet {
            id: sheet
            c: win.look
            groups: [
                { title: "Contacts", keys: [Shared.line("move"), Shared.line("ends"), Shared.like("open", "l  o  ⏎  →", "To the card"), Shared.line("back", "To the sidebar (j k there, l back)"), Shared.like(["close", "back"], "Esc  h  ←", "On the card: back to the list"), ["PgUp PgDn", "Ten up, down"], ["Space ⇧Space", "Scroll the card"], Shared.line("panes"), Shared.line("move", "On the card: a line of it"), Shared.like("move", "↑ ↓", "On a narrow window's card: scroll (j k the next contact, Tab its lines)"), Shared.line("open", "…write, open or copy"), Shared.line("copy", "…copy it"),
                                           Shared.line("search"), Shared.line("close", "Clear the search")] },
                { title: "Editing", keys: [Shared.line("new", "New contact"), ["⌘E  e", "Edit the contact"], ["w", "Send email (a menu if they have more addresses)"], ["⌘S  ⌘⏎", "Save"], Shared.line("close", "Leave the editor"),
                                          ["Tab", "Next field"], Shared.like("delete", "d  Del  ⌫  ⌘⌫", "Delete the contact (asks first)")] },
                { title: "Window", keys: [Shared.line("stepView", "Previous, next in the sidebar"), Shared.line("views", "Go to a row of the sidebar"), Shared.line("reload", "Read the contacts again"), Shared.line("settings", "Settings: accounts, sync"), Shared.line("sidebar", "Hide or show the sidebar"),
                                         ["Click", "Copy a number, write to an address"], Shared.line("help"), Shared.line("quit")] }
            ]
        }
        AppToast { id: toast; c: win.look }
    }
    // Where the window is, over a reload on save (#4178), and a contact being edited, over anything (#5048)
    ContactsKeep { id: keep; win: win; searchField: searchField; editor: editor }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload { onReloading: keep.tick++ }      // the last second of an edit with it
}
