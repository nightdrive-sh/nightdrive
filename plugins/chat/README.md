# Chat

Channels and conversations with one person in one window: talk with people about what you like, without knowing
anything about IRC, servers or commands. **A prototype**: its channels, people and messages are made up, and nothing
reaches a network yet (#5147). It has no `plugin.conf` yet, so it is offered nowhere and its command isn't linked:
open it with `qs -p plugins/chat/app`, or `plugins/chat/bin/chat demo` to skip the first start.

- The sidebar has your channels in one list, whatever network each is on, then a small divider and your conversations with one person. A count is unread lines; a filled badge, a line naming you (or anything from one person). A network's name shows small only beside two channels with the same name.
- A channel reads quietly, its messages as a feed's posts (a round mark with the initial, the name bold and how long ago, a line between people): joins and leaves folded into one line, one person's lines under one name, a New line where you left off, a divider for each day. Who is here is a panel on the right (`w`), and a click on a name messages that person.
- A conversation with one person shows as bubbles, as a phone's messages; ⋯ › As a channel shows it as a channel does, to compare. It says when the other one isn't here (a message wouldn't reach them), and that it isn't end-to-end encrypted.
- Find a channel (`/`, the + by the title): one search over every network, the biggest first. Add a server… is last.
- The first start asks for a nickname, then offers #nightdrive and a few more to join.
- In a narrow window the parts take turns: up to 1000 px who is here comes in the sidebar's place, and below 620 px one part shows at a time (`Esc` back to the list).

## Keys

| Keys | |
| --- | --- |
| `?` | Chat's keys |
| ↑ ↓ or `j` `k`, `1`–`9`, `gg` ⇧G | Move in the sidebar, each conversation opening as you go |
| `Enter`, `l` or `o` | Write in it; `Enter` sends, ⇧Enter a new line, `Esc` back to the sidebar |
| `/`, ⌘F, `n` or ⌘N | Find a channel |
| `d`, `Delete` or ⌘⌫ | Leave the channel, close the conversation (⌘Z or Undo brings it back) |
| `w` | Who is here: show, hide |
| PgUp PgDn | Scroll the conversation |

⌘J and the window's top right corner are kept for Chat's Claude, to come.

## Commands

| Command | |
| --- | --- |
| `chat` | Open Chat, or bring it forward |
| `chat demo [NICK]` | Open it as after a while of use: every channel and conversation, the first start skipped |
| `chat restart`, `chat quit`, `chat log` | After a change to the app; quit; its log |
