# Companion

Nightdrive on a tablet or a phone: your Claude Code sessions, Tasks, Notes, Inbox, Deck, a big dictation button and six buttons of your own. It is an iOS app ([public beta in TestFlight](https://testflight.apple.com/join/RyMRtfJw)) or a web app on the home screen, and reaches the computer over Tailscale, from anywhere.

![Companion on an iPad: the home with your tasks, today's events, music and dictation, and a Claude Code session's question](releases/0.7.0-companion.jpg)

## Turning it on

You need the computer running Nightdrive, a phone or tablet, and [Tailscale](https://tailscale.com) on both, logged in as the same user. Nothing goes through a server of ours: the device talks to your computer inside your own tailnet.

1. **Tailscale on the computer:** Settings › Network › Tailscale (it comes with Nightdrive), logged in. In Tailscale's admin console › DNS, *MagicDNS* and *HTTPS Certificates* must be on (they are for a new tailnet).
2. **Companion on:** **Settings › Companion** (in the [Settings window](settings.md): Backup & Hub › Companion; or `nightdrive companion on`). It shows the address, `https://<computer>.<tailnet>.ts.net:8443`; Enter copies it, and `nightdrive companion url` prints it.
3. **Tailscale on the device:** the Tailscale app from its app store, logged in as the same user, connected.
4. **Open Companion there**, either way:
   - **Nightdrive's iOS app** (iPad and iPhone, a public beta: [join it in TestFlight](https://testflight.apple.com/join/RyMRtfJw) with Apple's TestFlight app): type or paste the address when it first opens. The computer's name is enough, `computer.tailnet.ts.net`: the app adds `https://` and the port. Tailscale's app lists the name under the computer (tap it to copy).
   - **The web app** (Android and other devices too): open the address in the browser, then add it to the home screen (Safari: Share › *Add to Home Screen*; elsewhere usually in the browser's menu). It is made on iPads and iPhones, and not yet tested on an Android device.
5. **Notifications** (the app only): tap the computer's name at the top and turn *Notifications* on; iOS asks once. They need `python3-cryptography` on the computer (Fedora has it; `sudo dnf install python3-cryptography` if not).

Not reaching it? See [Troubleshooting](#troubleshooting).

`nightdrive companion off` turns it off, `status --json` says how it is. It is off until you turn it on, then starts with the desktop. While no page has it open, the server sleeps and costs no battery.

## The home

![Companion on two iPhones: the home with your tasks and today's events, and the Sessions view with a tile for each Claude Code session and what it asks](screenshots/companion-phone.jpg)

The home has a tile for each app, beside the dictation button and the actions.

- **Tiles:** tall ones with their contents, *Tasks* and *Today*, then low ones: *Now playing*, *Sessions*, *Inbox*, *Notes*, *Recorder*, *Maps*, *Studio* and *Reader*. Each says how it stands in a line (*3 need you · 2 working*, *2 unread*, *42 notes*; on a phone, the first part only).
- **Plugins:** Today, Now playing, Recorder, Maps, Studio and Reader are there only with their plugin on the computer (Today with Calendar or Today).
- **Layout:** wider than a phone, two tiles in a row, the low ones three in a row on a wide screen once there are more than six, so they fit on one screen. A phone has one column that scrolls.
- **Your own order:** hold a tile until they wiggle, then drag it (hold another briefly to lift it too); *Done*, or a tap beside the tiles, ends it. *Tasks* and *Today* stay above the low ones until you give one of them a size; then they are tiles like the others. Phones and iPads each have their own order, which the computer keeps and [syncs](sync.md); a new app comes last. With *Reduce motion* on the tiles have a dashed outline instead.
- **Sizes:** while they wiggle, drag the handle on a tile's lower right corner: from the icon alone (1×1) to four wide and three high (*Tasks* and *Today* six), the others flowing around it. *Tasks*, *Today*, *Reader*, *Notes*, *Podcasts*, *Maps* and *Now playing* show more the larger they are: the newest item, then a list or a player. The rest stop at 2×1. A tap on *Today* beside its events opens [the whole day](#today). The widest is a phone's whole width, an iPad's half. At the bottom of the screen, hold the handle down at the edge for the next size; a tile with no room on its right widens to the left when you pull or hold its handle at the right edge. Sizes are kept with the order.
- **Computer off** (the red dot by its name): Sessions, Now playing, Ask Claude, Desktop, Studio and Reader are dimmed, and a tap only says it is off. The rest show what was last read.
- **Going back:** the arrow in the top left corner, a swipe from the left edge, or a browser's Back. Views and their pages slide in from the right as an iPhone app's do; on a page the swipe goes back one step, to its list. With *Reduce motion* on nothing slides.
- **Top bar:** the Nightdrive badge in the middle, *Away* (the moon) and the usage at the right. The badge has the computer's name and a dot for the connection (green, red when it is lost); in the iOS app a tap on it opens Companion's settings (the computers, the Hub, notifications). Wider than a phone it stays over every app's view. On a phone it is on the home only, and a view has its own ←.
- **Panel button** (top right): shows and hides Dictate and Actions beside every page. On an iPad they are open at the computer and closed while *Away*, so a conversation has the whole width; the choice is kept for each of the two. On a phone they slide in over the page, and a tap beside them closes them.
- **Times** everywhere are written as the computer's Settings › Region has them (*13:00* or *1:00 PM*), whatever the phone's language.
- **Colours** follow your theme.

## Sessions

A tile for each Claude Code session, in places that stay put: project managers' sessions (a name ending *Project Manager* or *PM*) first, in the bottom bar's order, then the rest in the order they started. Their icons are the bottom bar's, and a task's run inside another task says *in #N*, as there.

- **On the tile:** *Allow* / *Deny* a permission request, hold *Answer* to dictate an answer, *Stop* (Esc) a session. A session at work takes words too, as its terminal does mid-turn.
- **Links to tasks:** a task's *#N* in a task's or a project manager's conversation opens the task, as in Tasks; back returns to the same place in the conversation.
- **Copying:** a long press selects text in every conversation, note and message. A code block, and a command alone on its line, has a copy button; so has a command a task leaves you (*Yours to do*, on its page).
- **Questions with choices** (AskUserQuestion) show whole: each choice a button with what it means, a command in it as a block with a copy button. *Question* on the tile opens it. *Own answer* takes your own words instead; with several questions, *Send answers*.
- **Finished** (the green check): *End* ends it without asking.
- **A tap on a tile** brings its window up on the computer (while *Away*, it opens here instead). On a narrow tile, Show, Stop and End are icons alone.
- **Show** opens the session on the whole screen, as it goes:
  - Another session's message (a task's report to its project manager) is a card, one line high until tapped.
  - What it did before its newest text is one line, *14 steps, 3 notes · Bash, Read, Edit*, that a tap opens. The newest step shows while it works; a failed or denied one is counted in red.
  - A new answer longer than the screen stops at its first line; the round ↓ goes to its end. The same in a task's, a project manager's and Ask Claude's conversation.
  - Scrolled back, what you read stays in its place as new lines come, and isn't folded into the steps; the ↓ glides to the newest and follows again.
- **Writing:** the field is always under the conversation, with *Stop* inside it while Claude works; ⌘ or Ctrl + Enter sends from a keyboard. A question or a permission request takes its place until answered. Words you haven't sent wait there while the session is closed. *End*, at the top, closes the session's window on the computer.
- **A field to Claude** (a session's, a task's, a project manager's, Ask Claude's) is one row until you tap it, then grows with your words, its buttons under them: *+* adds pictures, the round one at the right is the microphone while the field is empty and Send once it has words.
- **The microphone in a field:** tap and talk, and the words come into the field to check; hold it, and they go when you let go. What you send shows at once, faded until the session has it; words that don't get there say why and have *Send again*.
- **Into a terminal's session** in kitty (Nightdrive's default) your words go whatever window is in use, with the screensaver on, the screen off or the computer locked. Another terminal is brought to the front and typed into, which a locked computer doesn't allow.

**Tasks' runs** (Do task, `tasks_run`, a project's manager) are tiles too, with the task's number and title:
- Answer their questions and permission requests here. *This session* is Tasks' *Allow for this session*: the same kind goes through for the rest of it.
- Your words reach a running turn at its next step, else they start its next turn. Stop ends the turn; a tap opens the task in Tasks on the computer.
- *Done* in a run's view marks its task done (then *Not done* takes it back). Runs have no *End*: the session stays the task's.

## Tasks

The home's tile lists *Needs you* or *Today*, as the switch at its top right says (each with its count; the device remembers the choice). Tap a row for that task, the rest of the tile for Tasks (on a phone its first page, with the projects). With the computer off it still has those waiting for you, ready or with a plan.

The view is [Tasks](../plugins/tasks/README.md) as the desktop's window shows it.

- **Sidebar:** *Needs you*, *Running*, *Today*, *Upcoming*, the projects, *Archived* (when there are any; under *More* when there is one), *Done*. On a phone, and where an iPad has no room for it, it is the view's first page: tap a row for its list, ← or a swipe from the left edge to come back.
- **Rows** have the desktop's marks. Tap the ring to mark a task done (a done one's check opens it again). One with tasks inside has a ring of segments that fill as they are done, and takes a tap only once all are. A turn at work and *Your turn* aren't taps.
- **A task's page:** its title, number, type, state and due date, the note as Markdown (tap a box to tick it, a #number to open that task), the tasks inside it (*Add a task inside*) and Claude's conversation with a field to message it. On a phone the note and *Claude* take turns. While you write there, the title makes way and the conversation stays at its end over the keyboard.
- **Its buttons**, as its state allows: *Edit*, *Later*, the project's *Land* (*Land in dev* in Nightdrive), *Accept plan*, *Done* (which asks first about your own steps not ticked, and tasks inside, then goes back to where you came from, with *Undo*). With the computer off, those only it can do are dimmed. One you press says how it goes (*Landing…*, then *Landed*) until the page shows the new state; one that didn't work is itself again at once, and a message says why.
- **Yours to do**, the steps a task leaves you: a tap on one ticks it, another opens it again, here and on the computer alike (which must be on). Its command is only copied, never run from here.
- **Editing:** tap the title, the due date or *Edit* by the note, for a sheet with *Cancel* and *Save*. A note changed elsewhere meanwhile keeps both: lines changed in both come back in both versions to tidy up.
- **New task:** its title, with the due date, project and type as buttons under it; Enter or *Add*. *Picture* gives it pictures (photos, camera, files, or pasted), which become its attachments. A photo is scaled to 2560 pixels first, a screenshot goes as it is. It reads *new* until a computer gives it its number.
- **Project Manager:** the robot in a project's head opens its manager in the list's place, with its conversation and a field (the first line starts it); *Stop* while it works. What it asks, a question or a permission, is over the field to answer there, as in a task's conversation.
- **Quick tasks**, under *Needs you* while the computer answers: notifications put off with *Later* and your steps on tasks. ✓ clears one, a step opens its task.
- **Computer off:** *Needs you* has what the tasks' files say; a task's conversation is the last one read on this device, read only.
- **With a [Hub](hub.md)** (the iOS app), Tasks is the app's own copy: it works with the computer off and no network. The line under the view's name says how the sync stands (*Synced 14:05*, *Offline · 2 waiting*, *Syncing…*); a phone has only a mark after the name, when it needs a look. A task changed on two devices merges as [the Hub](hub.md) says.

## Notes

The tile opens [Notes](../plugins/notes/README.md) as the desktop's window has it.

- **Lists:** the folders and #tags (*All notes* first), in a drawer below a wide screen and in the menu under the name on a phone. The notes are newest first, with the search floating at their foot.
- **Reading:** a note is Markdown under its title, with its pictures. Tap a box to tick it, a #tag to see its notes.
- **Editing:** *Edit* gives its Markdown whole, saved as you stop typing and when you leave. A note whose file was named after its title is renamed with it, as on the desktop.
- **New** writes a note in the folder picked, made once it has words and named after its heading. The bin moves a note to the computer's trash.
- **Conflicts:** a save never writes over a change made elsewhere meanwhile. You get *Keep theirs* and *Keep mine*; left without picking, yours becomes "Title (not saved)".
- **No answer:** what you wrote stays on the device, over a reload too, and is saved once the computer answers.
- **With a [Hub](hub.md)** (the iOS app), it is the app's own copy of `~/Notes`: it works with the computer off. A note edited here and elsewhere before they synced is kept twice, the phone's as "Title (iPhone)", as [the Hub](hub.md#notes) does.

## Inbox

The tile, with how many are unread, opens [Inbox](inbox.md)'s messages, newest first. Opening one marks it read.

- **Pictures:** tap one for the whole screen. Pinch or double-tap to zoom, swipe sideways for the message's others, swipe down, × or Back to return.
- **Under a message:** *Mark unread*, *Archive* (with *Undo*), and *Done* when it is about a task.
- **Layout:** on an iPad on its side, list and message side by side with *Inbox*, *Unread* and *Archive*. Elsewhere a drawer (its button, or drag right on the list); on a phone the menu under the list's name. In the archive, *Back to Inbox* takes a message back.
- **Search** floats at the list's foot (× empties it) and finds messages with every word in the title, text or sender.
- **Files:** sound and video play in the message (Ogg is converted to AAC on the computer, which needs `ffmpeg`). A PDF opens in the browser; other files download, so none runs as the page.
- **Buttons:** an address opens in the device's browser, a task in Tasks here. Open, run, the session, Try and Land act on the computer, so they are dimmed while it is off or when the message came from another computer. A run shows its whole command and folder first and runs only from *Run* there; Land shows its commits first.
- **With a [Hub](hub.md),** every computer's messages are here, each saying where it came from (*Godot build · laptop*). In the iOS app the Inbox is then the app's own copy: it opens with the computer off, and what you read or archive syncs back.

## Deck

With [Deck](../plugins/deck/README.md) on the computer, the *Now playing* card has the track, its cover and how far it is, with previous, play/pause and next (♡ where there is room). With nothing playing it has the last track with play.

- **Tap the card** (beside its buttons) for Deck itself: Now playing with the playhead, the volume and the speaker (the computer's sound output, e.g. a Sonos or AirPlay speaker), and the Shelf, Curated, Radio, Search, Queue and History.
- **Playing:** an album plays from its page, a song from its row (the button beside it queues it). A track tapped in Queue plays now, the ones before it leaving the queue.
- **Pick for me** in every page's head plays an album not played in a while, from Curated on Curated, from the shelf on the Shelf.
- **Moving around:** the sections are in a sidebar (on a phone the menu under the page's name). ← by the name goes back a step (album to artist, artist to Shelf); the top bar's arrow leaves Deck.
- **Search** asks Spotify, so it searches on Enter or the magnifier, not as you type.
- It all plays on the computer, so with it off the card is dimmed.

## Claude

- **Ask Claude:** the round button at the home's bottom right opens the desktop's [Ask Claude](claude.md) in a drawer over the page, the same conversation as its toast: each step, the answer as it is written, and what it found.
  - Hold the round button and talk: let go and it is sent, and the drawer opens with it.
  - Pull the drawer down, tap beside it or go Back to close it: the drawer opens again where you were, with the words you were writing.
  - While Claude works, the button's eyes look about and a light goes round its edge now and then (not with Reduce Motion).
  - With the computer off the button is dimmed, unless the Hub's Ask Claude is there.
  - The field at its foot is a session's: write, tap its microphone to talk into it, or hold it to talk and send.
  - *Stop* in the field ends a request; *New* starts a new chat, as does a request after 15 minutes.
  - Claude has Nightdrive's tools and your Access, as at the desk. A dictated request it wasn't sure of, or one that failed, shows its answer large.
- **Ask Claude on the Hub:** with the computer off, the iOS app can use the [Hub's Ask Claude](hub.md#ask-claude-on-the-hub). The conversation says *On the Hub* at its top: Claude reads and changes your tasks, notes and Inbox there, nothing else (no Mail, Deck, devices or the web), up to 30 requests a day.
  - The two conversations stay apart, and the view shows the newer one: with the computer back, the Hub's stays until the computer's is used again (at the desk too). A request while the other machine's is in view starts a new conversation where it goes.
- **Pictures for Claude:** *+* under the words in a task's conversation, a session's and Ask Claude's adds pictures (photos, camera, files, or pasted) into the field over the words, scaled as a new task's. Each is kept on the computer where the desktop keeps a pasted one (the task's attachments, the project's folder, else Companion's own for 30 days), and the message names it. In your message each is small, several side by side: tap one for the whole screen. With the computer off, or the file gone, its name is there instead. Not with the Hub's Ask Claude.
- **Pictures from Claude:** one it names by its path (a screenshot in `/tmp`, say), in a conversation or a question, shows as a thumbnail under its words. Tap it for the whole screen, as in Inbox. It comes from the computer: with that off, or the file gone, only the path is there. An SVG stays a path too.
- **Claude's cards:** while you are *Away*, the card Nightdrive shows before Claude sends, switches a device or installs ([Claude › The card](claude.md#three-kinds-of-tools)) comes here, over whatever is open. It shows the tool and all it would do, with *Deny* and *Allow* (*Allow all* where offered); a long one allows once scrolled to its end. It waits 5 minutes, then it is a refusal; answered at the computer, it goes.
- **Usage:** the gauge in the top right corner has every Claude account's 5-hour and week limits.

## Dictation and actions

- **Dictate:** hold the button and talk; let go and it goes to the window that has the keyboard on the computer, which the panel names. A Claude session gets it with Enter, as its prompt. In Tasks with no field in use, it goes to the task's or Project Manager's field and waits for Enter ([Dictation](dictation.md)).
- **A tap** on Dictate, or *New session*, opens a box with the same button, and *Write* to type instead.
- **The computer's microphone** (the iOS app): with the computer's lid closed, its dictation key (F5, Fn; with Hyper or ⌘⌥ for Ask Claude) listens through the app while it is open in front. The app shows *Listening for <computer>*, the dictation card names the device (*IPAD*), and the words go where the computer's own dictation would put them.
  - They are recognised on the device. While the computer wants it and the iPad charges, its screen stays on.
  - With the lid open the computer's own microphone listens; closed with no app ready, the next one ([Dictation › The lid closed](dictation.md#the-lid-closed)).
- **Actions:** tap an empty slot to pick what it does (Lock, Mute mic, Do not disturb, music, a new Claude session) or write a command of your own. Hold a slot to change it.

## Today

The tile has the day's events: today's (all-day first, past ones dimmed), then tomorrow's, and how long until the next. A day without any says what else it has (*5 tasks · 2 unread*). A tap on an event shows its time, place and calendar, *Join* opens its video call, and a tap elsewhere opens the view.

- **The view** is the computer's [Today](../plugins/today/README.md): *Calendar*, *Tasks*, *Needs you*, *Quick tasks*, *Claude suggests*, *Mail*, *Inbox* and *Sessions*, each a card of its first five, side by side on an iPad. *Show all*, a card's name or the sidebar (on a phone a menu: tap the title) shows one whole. An empty one isn't there.
- **A tap on a row** opens it here: a task in Tasks, a message in Inbox, a session; Back returns to the same place. Mail only shows who wrote and what about: read it on the computer.
- **A task's row:** the ring marks it done, the calendar button moves it (today, tomorrow, next Monday, in a week, no due), a suggestion's *Today* puts it on today. Each has *Undo*, which puts back what went with it too (a repeat, what it waited for, the tasks inside); in the iOS app a task done and undone comes back without what it waited for.
- **Without the Today plugin** on the computer the parts Companion has itself are there: no mail, no suggestions.
- **Computer off:** events, tasks, *Needs you* and Inbox as last read, dimmed, with their time. Tasks can still be done and moved. A line says what comes back with the computer. Mail's senders and subjects never go through the Hub, and aren't kept on the device.

## More views

- **Desktop** (the iOS app): the computer's own screen, to use it from the sofa or away, lock screen too.
  - Pick a screen when there are several, or **Extend**: a new screen of the device's size beside the desk's, on workspace 9 or the next free one down. It goes when the view closes, its windows back to workspace 1.
  - While it is shown, the top bar has an orange screen icon, whose menu ends it (*Sharing this screen*). Each time it opens with a new password, which the app gets by itself.
  - It needs `wayvnc` (`sudo dnf install wayvnc`, or the [VNC Display](../plugins/vnc-display/README.md) plugin's newer one) and listens only on Tailscale.
- **Recorder:** with [Recorder](../plugins/recorder/README.md), record an idea on the device and read it as text a minute later.
  - In the iOS app: *Record*, then *Pause* (*Go on*) and *Save*. It goes on with the screen locked; a phone call pauses it.
  - A saved recording (AAC, about half a megabyte a minute) goes to the [Hub](hub.md), or with no Hub straight to the computer. Made offline, it waits and goes when it can.
  - A computer with Recorder transcribes it (*Transcribe new recordings automatically*), and the transcript comes back to every device.
  - The list shows each one's length, where it is (*Waiting to send*, *Transcribing*) and its first words. A transcript opens beside the list on an iPad; tap a paragraph's time to play from there, *Copy* to copy it.
  - In a browser the view only lists and reads the computer's recordings.
- **Podcasts:** with [Podcasts](../plugins/podcasts/README.md), the same podcasts, *Up Next* and places as in its window on the computer.
  - The iOS app plays them on the device itself, the computer on or off, with the screen locked too: the lock screen has play, the skips and the position. With a [Hub](hub.md) you go on from the same place on the computer, and the other way round; started on one, it stops on the other.
  - *New episodes* are by day. An episode's ⋯ has *Play next*, *Add to Up Next*, *Mark as played* and *Download*. Drag *Up Next* by the dots at a row's end; its next one plays by itself.
  - Up Next's first episodes download by themselves on Wi-Fi and go once heard; others when you ask. With no network the downloaded ones play and the rest are dimmed.
  - Tap the bar at the foot for *Now playing*. *Search* finds podcasts in Apple's directory or takes a feed's address. *Settings* has the skips and the downloads, for this device.
  - *For you:* write what you like and Claude picks up to four podcasts, to hear or subscribe to. It needs the computer on, or [Ask Claude on the Hub](hub.md#ask-claude-on-the-hub).
  - A podcast whose files have no secure address (`https`) doesn't play on the phone. With no Hub, the phone has podcasts of its own.
  - In a browser the view lists and changes, and doesn't play.
- **Maps:** with [Maps](../plugins/maps/README.md), the same map, search and places as in its window on the computer. Whose data it shows is behind *©* at the map's lower right.
  - *Search* finds places and addresses as you type; a tap on the map tells what is there. A place's card has its opening hours, phone, website and address, as far as OpenStreetMap knows them.
  - *Route* on a place's card, or *New route* in the sidebar, finds the way there by car, by bike or on foot: its line on the map, time, distance and the other ways. Start from Home, Work, a favourite, a search or, in the iOS app, *My location*.
    - *Add stop* adds up to eight; drag them by the dots, × takes one off. By car it tells the accidents and road works on the way, and with [your electric car](../plugins/maps/README.md#your-electric-car) the charge left at each stop and on arrival.
    - *Charge*, *Food* and *Cafe* suggest one good stop on the way, [as on the computer](../plugins/maps/README.md#suggested-stops): *Accept* adds it, *Change* lists up to five others, *Earlier* and *Later* look elsewhere on the route. When your car's charge isn't enough, *Charge* goes through the [charging stops](../plugins/maps/README.md#charging-stops) it needs, and *Accept all* adds them at once. The computer finds them, so they need it on.
    - Tap a charging stop on the route, its row or its letter on the map, for how many are free now, the charge on arrival and leaving, and the time there. *Change* lists up to five other chargers for the same part of the way, [as on the computer](../plugins/maps/README.md#charging-stops), and the route and its charge are worked out again with the one you pick; *Undo* has the former back. *Remove* takes it off, and *Choose another place* puts any place in its stead.
    - *Open in Apple Maps* or *Open in Google Maps* opens it with its stops there (Apple Maps: iOS 18.4 or later), from where you are, for guidance as you go. It asks which the first time and remembers it on the device; the arrow beside it changes it. Only coordinates go along. They find their own way between the stops; Google Maps in a browser, without its app, may take only the first three.
    - The computer finds the route. When it doesn't answer, the device asks the route service itself, and the card says so: no accidents, road works or charge then.
  - *Save* adds a place to Favourites with a name and a note, *Edit* changes or removes it, and Home and Work get their address in the sidebar. They are the computer's own places, so with a [Hub](hub.md#maps-favourites) all your computers have them. They are in the order you gave them on the computer.
  - *Saved routes:* the bookmark saves an open route with a name, and they are in the sidebar and the search, [the same as on the computer](../plugins/maps/README.md#saved-routes). Saving, renaming and removing need the computer on; opening one doesn't. A route from *My location* can't be saved.
  - *Services nearby:* tap the empty search for restaurants, petrol stations, groceries and the rest, or type a kind's name (*huoltoasema*). Those you pick most on the device come first, *More…* opens the rest. They are on the map and in a list, nearest to the map's middle first; *Open now* hides the closed ones, and *Search this area* looks where you have moved the map. Pull the list down to see more of the map, tap its name to get it back.
  - *My location* (the crosshair at the top right, only in the iOS app): moves the map to where you are, with a circle as wide as iOS is sure of. Services, charging points and the search are then near you. It is read once for each tap, goes off the map in 10 minutes and stays on the device: the Hub and Claude never get it, and the map services see only the part of the map you look at and search in. Only a route you start from it takes it to your computer and the route service, and neither the device nor the computer keeps it. *Directions* to it, on a route turned round, gives it to the maps app. If you said no to iOS, the map says so and opens its Settings.
  - *Charging points* (the charger at the top right, Finland only): power, how many are free now and the price, on the map and in a list; a tap has the plugs, prices and hours. *Any power* and *Any plug* pick which show, at first as in Maps on the computer, then as you chose on the device.
  - *Accidents and road works* (the cone at the top right, Finland only for now): diamonds on the map, and a tap tells what it is and until when. They come from your computer, so away from it or with it off there are none, or those last read for half an hour. Tap the cone to hide them.
  - It works away and with the computer off: the map, the search, the services and the charging points come straight to the device, and the parts of the map you have looked at open without a network too (up to 80 MB). Your places are as last read, and a change waits on the device until this computer is on; other computers get it from there.
  - The sun and moon at the top right turn the map light or dark. Recents are the device's own.
- **Studio:** with [Studio](../plugins/studio/README.md), the songs it exports for the [Hub](hub.md) (Sync songs to Hub, ⌘O), newest first. Tap one to play it on the device, again to pause; drag the bar under it. Every computer's songs come once the Hub has them, a sidebar row for each; a song shows up about a minute after it was saved. They come from the computer, so the card is dimmed with it off.
  - **Control**, first in its sidebar when the computer has Studio, is the song open there under your fingers, best on an iPad beside a MIDI keyboard: play and stop, play from the start, record, the metronome, the position, undo, and the picked track's sound (the synth's rows with the curve's points, FM, instruments, drum kits, presets, Vary). Several sliders turn at once, and what you turn with any finger down is one Undo. A touch alone changes nothing; a double tap puts a slider back. The track picked is Studio's own, so the keyboard plays the one you turn. Record counts in from a stop, its beats in red where the position is; while the song plays it starts and ends a take at once, the song going on. **Effects** beside Sound is the track's chain in its order: tap one for its presets and sliders, or its switch to turn it on or off; the one picked there is the iPad's own, and adding, removing and the order stay in Studio. **Mixer** has every track's Volume, Pan, Mute, Solo and level meter side by side, and the master's meter and effects; tap a name to pick the track. An audio track is armed with **Arm**, on its Sound page or in the Mixer, and its input's level shows; which input it is, is picked in Studio. A take that goes wrong (the disk full, nothing recorded) is said on the page until you touch it. The screen stays on while Control shows a song, on battery too; a minute after Studio is closed or the computer is gone it may sleep again. With Studio closed, **Open Studio** opens it on the computer.
- **Forge:** while [Forge](../plugins/forge/README.md) has a print (printing, paused, done and on the bed, or waiting for its time), a card follows Now playing (*22 % · 1 h 20 min*, *Starts 23:10*).
  - It opens the print as Forge's window shows it: the camera (a picture every 2 seconds), progress, time left, layers, and the nozzle's and bed's heat.
  - *Pause* (*Go on*) and *Stop* work as at the desk; Stop asks first. A waiting print has *Cancel*. The phone never reaches the printer itself.
- **Reader:** with [Reader](../plugins/reader/README.md), the card has how many stories are new and the top headline. It opens *New*, *Read later*, *Saved* and each feed.
  - The switch at the head's right shows a front page of cards or a list. A story opens in Reader's type, beside the list on an iPad on its side.
  - Opening one marks it read; New keeps its order, the read ones dimmed, until you pick a list again. The clock and bookmark put a story in Read later or Saved.
  - ↻ fetches now, as the view does by itself when the last fetch is over half an hour old. Books and magazines stay on the computer. With the computer off the card is dimmed; with it offline, the stories it keeps still open.

## Away and notifications

- **Away:** when the computer is locked or has had no input for 5 minutes, the top bar's moon lights up. A tap on a tile then opens the session here instead of bringing its window up there, and questions and permission requests reach the page even from the window that has the keyboard. Tap the moon to say it yourself: that holds until the computer sees you lock it, leave it or come back.
- **Notifications** (the iOS app, with *Notifications* on): the computer sends its own to the phone.
  - Always: Remind's reminders, with Done and Later (15 min, 1 h, Tomorrow 9:00), on an Apple Watch too, answered on the computer without opening the app. With the computer asleep or off they come from the [Hub](hub.md#reminders-on-the-hub), once that is set up, and the buttons answer through it.
  - Always: a Mac whose [graphics have stopped](mac.md#when-the-graphics-stop), as its own screen can't say it.
  - Always: one you asked for on the phone, from Claude ("send a notification to my phone when Matti replies", "… when this is done") or [a rule](signals.md#on-your-phone). It has nothing to mark done. At most 10 an hour from each rule, 30 from Claude; the rest show on the computer.
  - While nobody is at the computer (locked, or no input for a minute): a Tasks run's question or Allow / Deny, Claude's card (its tool's name only), a task Claude says is ready, a Claude session's question, permission request or ✅, an Ask Claude answer, and a [Forge](../plugins/forge/README.md) print that is ready, failed or was stopped.
  - None on a device that has that conversation, or Claude's card, open in front: you see it there. Your other devices still get theirs.
  - A tap opens the task, session or conversation in Companion.
  - Nothing else from Mail, Calendar or other apps (the phone has its own), nothing in Do not disturb, and a permission's notification never shows the command.
  - They are end-to-end encrypted: the relay (`notify.nightdrive.sh`) can't read them.
  - A print's comes from the computer that started it, once it is awake to see the end. One the printer's computer began at its time comes from there when the other sleeps, if the phone has that computer in Companion too.
- **On a phone** a view's head has only ← and its name while all is well. A crossed-out cloud after the name is red when the connection is lost or on an error, and amber when the sync of Tasks, Inbox or Notes needs a look (*Offline · 2 waiting*, *No Hub set*): tap it to see why.

## A new version

When the page on the computer has changed, *New version available · Reload* lies on the bar at the top. A tap on it
loads it and comes back to where you were: the same view with the same thing open, scrolled to the same place, what you
had half written still there. If that is gone by then, its list opens. Opening Companion otherwise starts at the home,
as always. The place stays on the device, for two minutes at most.

## The app

- **Microphone:** asked once and kept (the web app asks again now and then); dictation uses the device's own speech recognition.
- **To the start:** a tap at the screen's very top (the status bar) scrolls what is in view to its start: the home, a list, a page or an open sheet. On an iPad it is the column under the tap. A conversation goes to its start too; its ↓ brings you back.
- **Several computers:** it knows them all and shows one at a time. Tap the computer's name at the top (or *Change computer* when it can't reach it) to pick another, add one or set the [Hub](hub.md)'s address, each with whether it answers now. The addresses are kept in the device's Keychain.
- **With a Hub,** it keeps its own copy of Tasks, Notes, Inbox and Podcasts and syncs them in the background. A change made without the Hub waits and goes when it answers.
- **Offline:** it keeps a copy of the page, so it opens with the computer off. Sessions, Dictate and Actions are dimmed then. With a Hub, Sessions and Today show what the computer last wrote there (a session's new state or question within seconds, the rest at most once a minute, and before Sleep or a shutdown), dimmed and read only, with the time (a Tasks run's tile opens its task in Tasks).
- **Updates:** a change to the page on the computer reaches the app the next time it opens (or *Reload*, [below](#a-new-version)), with no update of the app.
- **Its code** is open, MIT-licensed: [nightdrive-sh/nightdrive-companion](https://github.com/nightdrive-sh/nightdrive-companion), with how to build it yourself.

## Limits

- Several computers: each has its own address, and a web app of its own; the iOS app knows them all.
- Sending text and Stop bring the session's window to the front on the computer first.
- A permission request for an edit, a write, an MCP tool or a long command has *Review*: what it would do whole (the file, the text out and in, the tool's input), with Deny and Allow. A character that wouldn't show is written as ⟨U+…⟩. One over 200,000 characters is answered in the terminal.
- A question or permission request stays here while it is open in the terminal, up to a day, and goes once answered anywhere. With an older Claude Code it is here for about ten minutes, and not when asked while you were in that session's window (unless away): the tile says to answer it in the terminal.
- Dictation uses the browser's speech recognition (Apple's in Safari); in the app, the device's own. Where there is none, a tap opens a box to write in.

## Security

- Only your own Tailscale user gets in, from their own devices: not a tagged one, not over Funnel. Nothing else on the computer reaches the server.
- Anyone with that device in hand can type into your sessions, and a command in a slot runs on the computer as you: keep the device locked.
- A device that opens Companion or sends it any request (curl, a script) for the first time shows a notification, with *Turn Companion off*. `nightdrive rules mute default:companion.connected` stops it. Devices connecting and leaving pass on the signal bus ([signals.md](signals.md)).

## Troubleshooting

- **Not reaching it:** Tailscale must be connected on the device (its VPN switch on) and the computer awake; the app's *Try again* looks once more. The app checks the address when you add it and says why it can't reach it.
- **Only this computer's own Tailscale user:** the device is logged in as another Tailscale user, or is a tagged one.
- **Run once: sudo tailscale set --operator=$USER:** run that in a terminal, then turn Companion on again.
- **sudo tailscale serve --https=8443 off:** Tailscale wants root for another socket or path in serve. Run it, then turn Companion on again.
- **A page that didn't load whole** loads once more by itself; when that fails too, it says so, with *Reload*.

## How it works inside

- Companion is served from a port on the computer's loopback (127.0.0.1:8747), not a Unix socket, so Ferry and others can change `tailscale serve` without sudo. An older Companion's socket entry moves there by itself when the server starts.
- How the page and the server talk: [config/companion/protocol.md](../config/companion/protocol.md).
