# Chat

Channels and conversations with one person in one window: talk with people about what you like, without knowing
anything about IRC, servers or commands. **A preview**, on real networks (#5149): a
[soju](https://codeberg.org/emersion/soju) on this computer stays on them for you, keeps the history, and keeps
receiving while the window is closed. It isn't installed by itself: install it from Launcher › System › Install ›
Plugins (tagged PREVIEW), which builds soju from source (Go 1.26 or later, a minute or so) and puts Chat among the
apps; `chat demo` shows a made-up world instead, for pictures.

- The sidebar has your channels in one list, whatever network each is on, then a small divider and your conversations with one person. A channel with unread lines is white and in heavier type with its icon in the theme's colour and their count; one you've read is dim. A filled badge is a line naming you (or anything from one person). A network's name shows small only beside two channels with the same name.
- A channel reads quietly, its messages as a feed's posts (a round mark with the initial, the name bold and how long ago, a line between people): joins and leaves folded into one line, one person's lines under one name, a New line where you left off, a divider for each day. Lines one sender sends together (a service's reply, a pasted block) are one bubble.
- A click on the channel's name shows its details (the whole topic, the network, how many are there).
- Users is a panel on the right (`w`, or its button): the channel's operators, who is talking now, who spoke earlier today, the rest and those away, each with how long since they last spoke (from the lines Chat has loaded).
- A click on a name (a right click on its row or line too) opens its menu: Message, Mention, and in a channel you run, the operator's rows ([Running a channel](#running-a-channel)).
- In the field, `/msg name words` messages someone, `/join #channel` joins one, and `/me` says what you do; the rest are in [Commands](#commands) and `/help`. Another command, or one without its words (a bare `/me`), is said on the field's line, never sent: no line that starts with one `/` goes out as text (`//` starts a line with `/`).
- Services' unasked notices (ChanServ's greeting, SaslServ's logins) don't open conversations: a greeting is a quiet line in its channel. One you write to (`/msg ChanServ …`) is a conversation like any.
- A channel or conversation opens where you left off (the read marker soju keeps, up to 1000 lines back) and scrolling to the top loads earlier lines, a page at a time, back to the first. soju keeps all of it, on the Hub too. Scrolled back and switched away, it reopens on the same line on this computer, Chat closed between too, unless you've read further on another device. A line naming you is tinted across.
- At the end the view follows new lines while you're there. With another window active, or nothing touched for a minute, a New line marks where you were and the view stops once it is in the middle: the ↓ takes you to the latest. Scrolled up, the view stays on its line.
- `@` and a name's start in the field offers the channel's people (↑ ↓, Tab or Enter picks, Esc closes): IRC's way, it writes `name: ` at the line's start and the bare name elsewhere. An `@name` typed by hand goes out the same way, without the `@`; an `@` before anyone not there (an email address, `@home`) stays.
- A conversation with one person shows as bubbles, as a phone's messages; ⋯ › As a channel shows it as a channel does, to compare. It says when the other one isn't here (a message wouldn't reach them), and that it isn't end-to-end encrypted.
- Find a channel (`/`, the + by the title): one search over every network, the biggest first, from a list of their channels fetched at most once a day (the first time takes up to a minute; a network new to Chat at once). Channels with fewer than three people aren't listed, but the first start's channels are always found.
- The word you search for is a channel's name too, on top (with or without its `#`): Enter joins it on the network you're on (Libera before any), or starts it if no one is there ([Your own channel](#your-own-channel)). A channel of exactly that name found on another network comes first instead, and Enter joins that one.
- On Libera a name with two hashes (`##rust`) is an unofficial channel about a topic, with no project behind it: that is its real name.
- Other networks… (last in Find a channel) lists the networks Chat knows that you aren't on, each with what it is: pick one to see its channels, and join or start one there as on Libera. A server of your own… at their end takes an address (`irc.example.org`, or with its port, `irc.example.org:6697`), over TLS only. With a Hub every computer's Chat has it too. ⋯ (or `d`) on its row removes it, from every computer; one whose first connection never comes up goes by itself.
- The first start asks for a nickname, then offers #nightdrive and a few more to join; reserving the name comes later, where it matters (Your name on a network). soju joins a network only once you join a channel on it; Find a channel asks every network for its list straight from this computer.
- A message to someone who isn't on the network isn't kept for them: Chat says it wasn't delivered.
- In a narrow window the parts take turns: up to 1000 px Users comes in the sidebar's place, and below 620 px one part shows at a time (`Esc` back to the list).

## Networks

Libera, OFTC, Rizon, DALnet, hackint, IRCnet and QuakeNet. All but QuakeNet use TLS with a certificate that checks
out; EFnet (self-signed) and Undernet (no TLS) are left out for now. The list is `backend/networks.json`.

QuakeNet, where #pulina and other Finnish channels are, has no TLS at all, so Chat reaches it unencrypted
(irc.quakenet.org, port 6667): what you write there, and your password if you ever give one, crosses the internet as
plain text. Find a channel › Other networks says so on its row.

IRCnet, where most Finnish channels are, is reached through one server, ircnet.tngnet.nl in the Netherlands: its
Finnish servers have no TLS, and its shared names (open.ircnet.net, irc.ircnet.com) hand out a server whose
certificate names only itself. IRCnet's servers let in only some countries and providers; this one took a Finnish
home connection on 15.12.2026. Its channel list is partial, as IRCnet itself says.

### Who sees your address

Chat connects from this computer, so the networks see its internet address, and on some so do the people there (in
a name's details), which tells roughly where you are. The first start says so in one line.

| Network | What others see | How it is hidden |
| --- | --- | --- |
| Libera | your address | a cloak with a registered account (automatic for new ones with a verified email) |
| OFTC | your address | a registered account and NickServ `SET CLOAK ON` |
| hackint | not documented, taken as your address | a registered account and HostServ |
| Rizon | only your provider's name (+x, automatic) | a vhost asked from staff |
| DALnet | nothing (+H, automatic) | |
| IRCnet | your address | not possible |
| QuakeNet | your address | a Q account, logged in with Q's AUTH, then user mode `+x` (by hand: not in Chat) |

Sources: libera.chat/guides/cloaks, oftc.net/UserCloaks, hackint.org/faq, wiki.rizon.net (User Modes, VHost),
dal.net/kb 450 (read 14.12.2026); IRCnet: what its server showed of this computer (15.12.2026); QuakeNet:
quakenet.org/help (user modes, Q's HELLO and AUTH) and its server (15.12.2026).

### Your name on a network

- **Reserving it.** The first time you join a channel on a network, a card above the field offers to reserve your name there, so no one else uses it while you're away; on Libera it also hides your address, and from a VPN or a cloud computer Libera lets in only reserved names. You give an email address, then:
  - Libera, Rizon: type the code from the mail into the card, or open the mail's link (Libera's has one): the next time Chat opens it sees the name is yours.
  - DALnet: open the link in the mail.
  - OFTC: the name is yours at once; to keep it, solve the puzzle on the page the card opens (its link works for an hour, and Chat gets a new one when it's older), then press Done. OFTC has no SASL login, so soju sends NickServ's IDENTIFY each time it connects instead.
  - hackint: not in Chat yet. IRCnet, and EFnet (not in the list yet), have no way to reserve a name at all.
  - QuakeNet keeps no names either: its Q bot keeps accounts (made with `/msg Q HELLO`, its password from a page behind a puzzle), not nicknames, so the card only says so. A channel there is kept by asking for Q with such an account (`/msg R REQUESTBOT #name`).
- Chat makes the password and soju keeps it, so every connection after that logs in by itself: you never need the network's own pages or commands.
- Once the name is yours, the card shows the password with Copy, and it goes in your login keyring too (Passwords and Keys: "Chat: Libera aurora"); you need it only to use the name from another app. Later, ⋯ › Show the password.
- Not now on the offer means it isn't asked again; on the code, it is asked again the next time Chat opens, as the mail may still be on its way.
- **A name someone else has.** Chat says so where it happens: on that network you're `aurora_` for the moment, and the card offers to pick another name there or keep that one. Your other networks keep the name you chose.

### Your description

A few words others see with your name (IRC's realname: what `/whois` shows under it), the same on every network and
every computer: ⋯ › Your description, or click your own name. Up to 50 letters; empty is just your nickname. A network
with IRCv3 `setname` takes a change at once, another reconnects once to take it. Others' descriptions show at the
top of their name's menu, unless it is only their name again.

## With a Hub

`nightdrive hub setup you@server chat on` puts Chat's soju on the [Hub's](../../docs/hub.md#chat-on-the-hub) machine:
your channels stay joined while every computer is off, and each computer's Chat shows the same channels, history and
read marker, as it connects there by itself. The computer you turn it on from moves everything there; the others move
their networks, channels and reserved names the first time Chat opens, without asking (their history stays behind).

## Notifications

- A line naming you in a channel, or a message from one person, gives a notification while Chat's window isn't the one you're using: Open shows the conversation. They are the signals `chat.mention` and `chat.message`, so Notifications' rules and Do not disturb apply (`nightdrive rules mute default:chat.mention`). The text shows as it was written, never as links or formatting.
- With a Hub, your phone gets them too, from the Hub (Companion's notifications), a minute later and only if you haven't read it on any device meanwhile.
- ⋯ › Mute notifications on a channel or a conversation stops both, on every computer.
- With Chat closed the desktop isn't told: the phone is, with a Hub, and the line waits in Chat, with the top bar's dot.

## In the top bar

- Chat's speech bubble gets the bar's red dot while a line naming you or a message from one person waits unseen (not ordinary channel lines, nor a muted channel). Reading it in Chat, or on another device, takes the dot away.
- Its menu lists your channels, then your conversations with one person: the ones waiting first, with how many in red; then those with other new lines, white and in heavier type with their count beside the name; the read ones dim, as in the window. A click opens Chat there, Open the window. It says when Chat isn't connected, or a network is down.
- It follows soju with the window closed too (the user unit `nightdrive-chat-watch`). With this computer's soju stopped, as after a restart until Chat opens, the bubble dims and keeps what was waiting.

## Keys

| Keys | |
| --- | --- |
| Hyper K | Open Chat, or bring it forward |
| `?` | Chat's keys |
| ↑ ↓ or `j` `k`, `1`–`9`, `gg` ⇧G | Move in the sidebar, each conversation opening as you go |
| `Enter`, `l` or `o` | Write in it; `Enter` sends, ⇧Enter a new line, `Esc` back to the sidebar |
| `Tab` | From the sidebar to the field (or the search open), and back |
| Ctrl ↑ ↓ | The conversation before or after, from the field too |
| ⌘K | Go to a channel or person: a few letters of its name, `Enter`; the unread come first. A name you're in nowhere leads to Find a channel |
| `/`, `n` or ⌘N | Find a channel (⌘F too with none open) |
| ⌘F | Search the channel's or conversation's messages ([Search](#search)) |
| `d`, `Delete` or ⌘⌫ | Leave the channel, close the conversation (⌘Z or Undo brings it back) |
| `w` | Users: show, hide |
| PgUp PgDn | Scroll the conversation |
| ⌘End, or `End` with nothing written | The conversation's latest line, as the round ↓ does; it shows while you read back, with how many lines are below |
| Mouse back, or two fingers to the right on the touchpad | Back from the messages found or another network; narrow window: to the channels |

⌘J and the window's top right corner are kept for Chat's Claude, to come.

### Where you were

After a restart, an update or a crash Chat opens on the same channel or conversation, scrolled as it was, and the same
search of its messages. Closed by you it opens on the same conversation. What came meanwhile stays unread until you
touch a key or the mouse.

What you had written and not sent is in its field again too, in each conversation, however Chat ended; nothing is sent
until you send it. In a channel you left or a conversation you closed it waits until you open that again. It is kept on
this computer, readable only by you (`~/.local/state/nightdrive/drafts/chat`), and in your encrypted backup if you have one. What looks like a password command
(`/msg NickServ identify …`, `/oper`, `/pass`) isn't kept, nor what you write to a network's services.

### Search

- ⌘F in a channel or a conversation searches its messages: all soju keeps, the ones you haven't scrolled back to too, newest first, each with who wrote it, when, and the words marked.
- ⏎ or a click shows the message in the conversation, highlighted, with the lines around it (loaded as needed); `Esc` takes the conversation back to its latest line.
- soju matches whole words. A message further back than some 20,000 lines from the ones loaded can't be shown there, and Chat says so.

### Your own channel

- **Make it yours.** Join a channel no one is in (type its name in Find a channel, or `/join #name`): you're its operator while you stay, and a quiet line in it says so. To keep it when you're away, reserve your name first, then `/msg ChanServ REGISTER #name`: ChanServ's answers come in a conversation of their own.
- **Not listed?** If ChanServ says the channel is secret (`+s`), turn on Visible in searches in its details (a click on its name): it is then in the network's list, and so in Chat's search.

### Running a channel

What an operator does is behind clicks; the commands do the same for those who know them.

- **A name's menu** (a click on it, a right click on its row): Make operator or Remove operator, Give voice or Take voice, Remove from the channel (with a reason, if you like). Only an operator sees them.
- **The channel's details** (a click on its name): Edit topic (`Enter` saves, `Esc` lets it be), where you may set it: an operator, or anyone where the channel lets everyone. An operator also has Visible in searches and Invite someone…. ⋯ › Edit topic opens the same field.

## Commands

In the field (the channel open is the one meant when none is named); `/help` shows them with the keys:

| Command | |
| --- | --- |
| `/me words`, `/msg name words`, `/join #channel`, `/part [#channel]` | Say what you do; a message to one person; join; leave |
| `/topic [#channel] [words]` | Set the topic (none: show it) |
| `/mode [#channel] +modes [names]` | A channel's modes, e.g. `/mode -s` |
| `/op name …`, `/deop`, `/voice`, `/devoice` | Make someone an operator or not, let them speak in a moderated channel or not |
| `/kick name [reason]`, `/invite name [#channel]` | Remove someone; invite someone |
| `/quote LINE` (`/raw`) | Send a line of IRC as it is, for anything else |

A mode set in a channel shows there as a quiet line ("aurora: sets -s"); what the network refuses (not an operator) is said.

From a terminal:

| Command | |
| --- | --- |
| `chat` | Open Chat, or bring it forward |
| `chat search TARGET WORDS` | The messages in a channel or with a person that have the words, newest first (`--json`; `--network NAME` where more than one has it) |
| `chat open NETWORK TARGET` | Open Chat at that channel or person (a notification's Open); also `nightdrive chat …` |
| `chat demo [NICK]` | Open it with a made-up world, as after a while of use (for pictures): the connection stops until `chat restart` |
| `chat restart`, `chat quit`, `chat log` | After a change to the app; quit; its log |
| `chat install`, `chat uninstall` | Chat among the apps (the installer's last step), or out of them and off the networks |

## Where things are

- `backend/chatd.py` is the window's connection (its README), and `backend/watch.py` the top bar's (the unit `nightdrive-chat-watch`, enabled by Chat's install, its file `~/.local/state/nightdrive/chat/unseen.json`).
- soju's data, the nickname, the passwords of the names Chat reserved (`names.json`, readable only by you) and the search's list are in `~/.local/share/nightdrive/chat`.
- soju runs as the user unit `nightdrive-chat-soju`, started by opening Chat (not at login yet): `systemctl --user stop nightdrive-chat-soju` takes Chat off the networks.
- soju and sojuctl are built by `backend/build-poc.sh` (the installer runs it with `--soju-only`) into `~/.cache/nightdrive/chat/bin`; without them Chat says so. When soju's pinned commit moves (a fix), `nightdrive update` builds it again and restarts a soju that runs (`install.sh --update`).
- `chat uninstall` takes Chat out of the apps and off the networks, and leaves its history.
- With a Hub, what every computer shares (the Hub's soju and its password, the muted channels, the phone's keys) is in `~/.local/share/nightdrive/chat-hub`, synced by the Hub, and this computer's own soju stays stopped once moved (`soju/moved`). `hub/` is the Hub's side: its README.

Needs: Go 1.26 or later and a C compiler, to build soju
Keys: Hyper K
