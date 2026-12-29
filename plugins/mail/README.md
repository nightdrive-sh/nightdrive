# Mail

A quiet mail client for the keyboard. New mail arrives as a notification you can answer from, and Claude writes a reply for you to read before it goes. Your mail stays on your computer, so it opens at once and works offline.

![Mail: the folders, a thread of four in the list, and the thread open](mail.jpg)

## Reading

| Keys | |
| --- | --- |
| `?` | Mail's keys. The ⌘ keys follow Mac Mail; on a PC keyboard they are Ctrl |
| ↑ ↓ or `j` `k` | Move in the list |
| `gg` ⇧G, Home End | The first or last thread (in the folders: folder) |
| `Space` ⇧Space | Page through the message |
| `/` or ⌘F | Search the account's folders but Spam and Trash (notmuch's query syntax); each thread shows the folder it is in. `Esc` clears it |
| ⌥F, or `Tab` in the search | While searching: only the folder picked (also how Spam and Trash are searched), or all again |
| `1`–`9` or Ctrl+↑ Ctrl+↓ | Inbox, Sent, Drafts, Archive, Spam, Trash, then your own folders |
| ⌘K | Go to a folder: type a few letters of its name, `Enter`. The other accounts' inboxes are in it too |
| ⌘B | Hide or show the folders |
| `h` ← or `Tab` | Keys to the folders, where `j` `k` (↑ ↓) pick one; `l` `o` → `Enter` `Esc` or `Tab` go back to the list |
| Ctrl+Tab Ctrl+⇧Tab | The next account |
| `Enter` or `o` `l` | The thread in a window of its own (in Drafts, the draft) |
| `t` | Text, HTML on the dark page, or HTML as it was sent |
| `.` | Show or hide the earlier messages quoted in a reply |
| ⇧H | The HTML in your browser, with nothing loaded from the network |
| ⌘⌥U | View Source: the message as it came, all its headers first (below) |
| `u` ⇧U | Mark unread; mark the whole folder (or what a search found) read |
| `a` `d` (⌘⌫) `!` | Archive, Trash, spam (in Spam: not spam) |
| `m` | Move to one of your own folders (or a new one), which sorts the sender there from now on (below) |
| `x` `v` | Cut the thread (or the selected ones), then `v` (or `p`) in another folder moves them there, as `m` or a drag does; ⌘Z takes it back, `Esc` lets the cut go |
| `i` | A note of your own under the newest message, or the one selected: Ctrl+Enter saves, `Esc` cancels (below) |
| `w` `b` | Select the next or previous message or note in the open thread; on a note `Enter` edits, `d` deletes. `Esc` lets go |
| ⌘Z | Undo; what can't be undone says so, and a second ⌘Z tries it once more |
| `s` | Select the thread and go on to the next, as in Files; `j` `k` then keep what is selected. `Esc` lets go |
| ⇧↑ ⇧↓ ⌘A | Select several threads (Ctrl-click adds one) |
| ⌘J | Claude beside the list, the keys in its field; again, hide it (below) |
| ⌘⇧N | New folder of your own in the account shown (New folder under the folders too) |
| ⌘⇧⌫ | Empty Trash, or in Spam empty Spam: asks first, and can't be undone (`d` in Trash deletes one for good). Mail that comes while it asks stays |
| Mouse back, or two fingers to the left on the touchpad | Narrow window: back to the threads |

- **Every move on the server too,** so your phone sees it.
- **Notes of your own** under a message ("paid 22.12."), only on your own computers; the search finds the thread by them.
- **A thread for Claude:** drag it out, or Copy Message ID, and Claude knows which mail you mean.
- **Threads read in order,** earlier messages and quoted history folded out of the way.
- **Clean text:** blank runs tidied, flowed paragraphs whole, and links showing where they really go.
- **Remote images and tracking stay off,** until you load them in the browser view.
- **Attachments** save to Downloads with a click, or drag out anywhere.
- **View Source** shows the whole message, headers and all.
- **Unsubscribe** from a newsletter with one button.
- **Invitations** go into Calendar, and Accept, Maybe or Decline answers the organiser.
- **With Contacts,** a button beside the sender opens their card, or adds them.

## Writing

| Keys | |
| --- | --- |
| `n` or ⌘N | New message |
| `r` ⇧R | Reply to all; to the sender only |
| `f` | Forward, with the attachments |
| Ctrl+Enter | Send |
| ⌘S | Save in Drafts |
| ⌘⇧A | Attach files (or drop them on the window, or paste them: ⌘V with files copied in Files or another file browser) |
| `Esc` | Close: saved again if it was saved before, a new one thrown away on the second `Esc` |

- **Saved as you write,** so a crash loses nothing; sending goes on in the background.
- **Attach files** from Files (`m`) or with `nightmail new FILE…`.
- **Replies from the right account,** your signature above the quote.
- **Addresses suggested** from your mail and Nightdrive Contacts.
- **Your email app:** Mail opens mailto: links.

## Claude writes the reply

- ⌘⇧C on a message has Claude write the reply, in the message's language. In the writing window, select a draft of your own ("say yes, but next week") and ⌘⇧C writes it out.
- The reply shows first, with what Claude read: `Enter` puts it in place, ⌘⇧C writes another, `Esc` cancels. Nothing is sent before Ctrl+Enter.
- The first ⌘⇧C asks what Claude reads: the whole conversation (the best replies), or only selected text. Settings (⌘,) changes it.
- It needs Claude Code signed in. The reply is written by `claude -p` with no tools, not even your MCP servers or connectors, so a message can't steer it into using them.

## Claude beside the list

⌘J, or the robot in the window's top right corner, opens Claude beside your threads: "which of these wait for my answer?", "sum up this thread", "what did Olli promise and by when?", "find the receipts of November", "archive the newsletters". It knows the open thread, the selected ones, the folder and the search; the threads it names are links that open them.

- **Cards to accept:** threads to archive, move or mark, and ⌘Z takes them back.
- **Nothing sent by itself:** a reply opens in the writing window, a receiver Claude added in the warning colour.
- **Only reads and proposes,** in the account on show, as Access allows.

## Your own folders

Below Trash, after a gap, are the account's own folders, such as Offers for advertising you want to keep but not see in the inbox. New folder (under them, or ⌘⇧N) makes one, and mail dropped on it goes into the one it makes; it is a real folder on the server, so your phone sees it too.

- **Drag a sender's mail** into a folder, and their mail goes there from then on.
- **Why it's there:** a line under the subject says, with Stop.
- **Rename or delete** a folder, on the server too; Settings lists the rules.
- **Sorted on this computer** as mail arrives, on your phone too.

## Notifications

- **Answer from the notification:** Reply, Reply with Claude, Archive and Delete, with Mail closed too.
- **Within seconds** in the inbox; the other folders every 5 minutes, ⌘R now.
- **Rules** can act on new mail: it is on the signal bus.

## Claude waits for mail

- **Wake Claude when a mail comes:** "wake me when Liisa answers, or in 2 hours anyway".
- **You allow each watch** on Nightdrive's card.
- **Within seconds,** once, and then it's gone.

## Details

- **Dragging a thread out:** a thread dragged out of the window (or a message by its header) goes as a line of text: its subject, sender, date and id. Dropped in a Claude Code terminal, it tells Claude which mail you mean, and Claude reads it with its mail tools, as Access allows. Picked threads go a line each.
- **A right click on a thread** (or the Menu key, ⇧F10): Reply, Forward, Archive, Move to Folder, read or unread, and apart at the end Spam and Move to Trash, as their keys do; with several selected, it acts on them all.
  - Its Copy Message ID puts that same line on the clipboard, to paste into Ask Claude or a task ("remind me of this on Friday").
  - ⌘C in the list copies the same line (a line each for the selected threads) when no text in the message is selected.
- **Folders hidden:** while the folders hide (a narrow window, ⌘B), the list's head has Mail's logo with a search button (`/`, ⌘F) and one for the folders.
- **A narrow window:** the list and the thread take turns: `Enter` or → opens the thread, `Esc` or ← goes back. Moving in the list marks nothing read, and `r` or `f` there answers the thread the list is on.
- **A paperclip** after a thread's date: a file is attached to a message in it. An invitation's own `.ics` doesn't count, nor do pictures in the text (a signature's logo).
- **A thread** reads by date, oldest first, with the newest message open at the end, even when it answers an earlier one. A draft you deleted isn't in it.
- **When the open thread goes elsewhere** (archived on your phone), the next one opens in its place, and it too is marked read only once Mail is in front.
- **New in the open thread:** a message that arrives in the thread you are reading, in the main window or a thread's own, shows in it at once, and is marked read when that window is in front (or once it is).
- **Recipients:** under a message's sender, whom it went to (To, Cc, and Bcc when your sent copy kept it), by name, many as "Anna, Pekka and 3 more". A click opens each with their address and the Contacts button; a click on a name closes it.
- **A right click on the sender or a recipient:** New Message to them, Copy Email Address, Copy Name and Address (and Open in or Add to Contacts); on a closed To or Cc line of several, the same for them all, the new message to all but you.
- **Folding:** under a thread's subject, who takes part and how many messages it has.
  - In a thread of three or more, every message but the newest folds to a thin tile (sender, a snippet, the time; a dot when unread): a click opens it in place, a click on its header folds it again.
  - A reply's quoted history (Outlook's From/Sent block and everything under it, Gmail's and Apple's "On … wrote:", a run of `>` lines at the end) folds behind Show earlier messages, in the text and the HTML view: a click or `.` opens it in place.
  - A forward stays whole, and nothing folds when Mail isn't sure where the quote starts.
- **Blank lines:** the text view shows a run of blank lines as one (also lines of only invisible characters, which newsletters pad with), and so does a reply's quote. The message itself stays as it came.
- **The text view:** a message sent as format=flowed shows its paragraphs whole, re-wrapped to the window; other messages keep their line breaks, as joining lines by guesswork would break lists, addresses and code. A link written as `[https://…]` shows without its brackets, and Outlook's `name<https://…>` (a shared file) as the name, linked, without the file icon's address before it.
- **Your notes:** `i`, or Add Note in a message's … menu or a right click (on the message, or on the thread in the list), opens a field under the message.
  - The note shows there on the theme's colour with its time, also under a folded message. A click edits it; a right click has Edit and Delete. Emptied, it is deleted. ⌘Z takes back a note added, edited or deleted.
  - It stays with its message in whatever folder that is moved to, and never goes to the mail server or anyone else. A draft can't have one.
  - The search finds a message by its notes' words, from a word's start, also together with the mail's own (`anna paid`, `from:anna paid`).
  - What you were writing is kept if you read another thread or close Mail. The notes are files in `~/.local/share/nightdrive/mail-notes`.
  - With a [Hub](../../docs/hub.md#mails-notes) joined, they are the same on all your computers.
- **Links:** a right click on a link in a message: Open Link or Copy URL (on an email link, New Message or Copy Email Address). Resting the pointer on a link shows where it goes, and a link whose words are another site's address (`www.bank.fi` going elsewhere) shows its real address beside them.
- **Remote images** stay off, and so does the sender's tracking: Mail keeps only a message's text, blocks, lists and tables, nothing that loads from the network. In the browser (⇧H), Load images brings them, still without scripts.
- **Attachments:** a click on one (or Save all) saves it straight to your Downloads folder (`xdg-user-dir DOWNLOAD`) without asking; a double click opens it.
  - Right-click it for Open, Save to… a folder you pick (it starts in the one picked last) and, with two or more, Save All to….
  - A name already there gets a number (`invoice (2).pdf`): nothing is overwritten. A notice says where it went, with Open and Show in folder; no folder opens by itself.
  - Claude's `mail_save_attachments` saves there too, unless told another folder.
- **Dragging an attachment:** drag one out of the message to put it somewhere else: onto a folder in Files, the desktop, a chat or a message being written. It goes as a copy of the file.
- **View Source** (⌘⌥U, or View Source in a thread's right-click menu) shows the newest message's whole source over the window in monospace, as the server has it: Received, Authentication-Results (DKIM, SPF), Message-ID, List-* and X-* headers, then the body. In a thread's own window, ⌘⌥U does the same.
  - `/` or ⌘F finds in it (⏎ or `n` the next, ⇧⏎ or ⇧N the one before), ⌘C copies what is selected, Copy headers (`c`) the header block, and Save .eml (⌘S) the whole message to Downloads. `Esc` closes.
  - A long message shows its first 256 kB; Save .eml has all of it.
  - Claude's `mail_thread` gives the headers too when asked (`headers: true`).
- **A message forwarded as an attachment** shows under the text with its headers; its files are with the others, and it is one itself (`Subject.eml`). What you open or drag out is copied to `~/.cache/nightmail/parts` first: Mail clears what is over a day old there, but for what a message being written or waiting to be sent attaches.
- **Unsubscribe:** a newsletter has an Unsubscribe button in the bar above it, after Spam (in the message's header, beside the attachments, when the bar has no room): its List-Unsubscribe header's link, else the body's own unsubscribe link; the newest message's in a thread. A web link opens in the browser, an email one as a new message for you to send; nothing goes out without you.
- **Invitations:** with Nightdrive Calendar, an invitation (an `.ics` in the message: a meeting, a train ticket) shows as a card under the header: what, when, where and from whom.
  - Add to calendar puts it in the calendar picked. When it is in one already, an updated invitation offers Update and a cancelled one Remove: nothing changes in your calendar until you press it.
  - Accept, Maybe and Decline send your answer to the organiser (a reply their calendar reads, from the account the invitation came to; the card says to whom), and Calendar keeps it with the event. Accept or Maybe also puts a new one in the calendar picked, which the card names.
  - Nothing goes until you press one; if something fails, the card keeps the reason until the next press.
- **Where you were:** after a restart, an update or a crash Mail opens on the same account, folder, search and thread, scrolled as it was. Closed by you (⌘W, Ctrl+Q, `nightmail quit`) it opens on the same folder, its list at the top.

### Writing a message

- **Attaching:** `nightmail new FILE…` writes a new message with the files attached, as Files' `m` does; a message being written takes them instead.
- **Drafts:** what you write is saved in Drafts as you go (a few seconds after you stop typing, and every half minute), over the same draft, so a crash loses little. Closing the window, Ctrl+Q and `nightmail restart` save it first; a draft you didn't change stays as it was. Thrown away with `Esc`, it leaves Drafts too. If its draft was sent or changed elsewhere meanwhile (Claude wrote a new version of it), saving stops and says so: ⌘S saves it again.
- **Two drafts:** a reply has one draft. When a message has two drafts answering it, or a draft and a reply you already sent, the thread says so in red under the draft, with Move to Trash (⌘Z brings it back), and so does the writing window before it goes. Continue writing opens the draft it is under.
- **Sending** goes on in the background, also when you quit Mail meanwhile. A message that can't be sent stays in Drafts, and "Not sent" in the sidebar tells why. If it can't be saved there either, Mail keeps it (`~/.local/state/nightdrive/mail-outbox`) and shows it until it is sent, saved or thrown away: opened and written on, it is there again if Mail is cut off before it is saved. One cut off in the middle (the computer went down) isn't sent again by itself: look in Sent first.
- **A missing file:** an attached file that has been moved or deleted stops the sending; the draft is saved without it, and says so.
- **Bcc:** Mail has no Bcc of its own, but a draft from another app keeps its Bcc: it shows under Cc, and the message goes to them too.
- **One at a time:** one message is written at a time: a mailto: link or `n` meanwhile says so in the writing window.
- **Replies:** a reply goes from the account the message came to; a click on From changes it. Your signature (Settings, ⌘,) goes above the quote, after a `-- ` line Mail adds, so mail programs know it for one.
- **Your email app:** picked as it (Launcher › Settings › Apps › Default apps), Mail opens mailto: links, and Hyper E opens it.

### Claude's proposals

- **What it can't do:** Claude only reads and proposes. It has no tool that sends, deletes, moves, makes rules, saves attachments or opens addresses, and no commands, files or web. The first time, the panel says what it reads and where that goes.
- **Threads to archive, move or mark** come as a card that lists each one, at most 100: click a box to leave one out, then accept. ⌘Z takes it back. ⇧Tab in the field goes to the newest card: ← → choose the button, ↑ ↓ the card, `Enter` presses, `Esc` goes back. Mail that came into a thread after the card stays. It never proposes Trash or Spam.
- **A reply** comes as a card with its receivers and whole text. *Open to check and send* puts it in the writing window; before that it is nowhere, not even in Drafts. You send it with Ctrl+Enter. Once opened, it stays in the conversation as a card: a click opens its thread and its draft to write on.
- **A receiver Claude added:** a mail can try to mislead Claude, so a receiver Claude added shows in the warning colour on the card and in the writing window, and Ctrl+Enter asks once more. So does one that comes from a Reply-To of an address the thread doesn't have. Web and email addresses in its answers are plain text, not links.
- **How much it reads:** for each message you write it searches up to 100 threads at a time and reads at most 30 (200 000 characters). A line over the field, counted by Mail, says how many it read and how many were left out; your next message lets it go on.
- **Which account:** it looks in the account on show, or in others when you ask. Spam and Trash it reads only while you have that folder open.
- **Access:** Settings › Claude › Access › Mail applies: with Read at Ask, one card for each message you write; at No, the panel only says so. With Modify at No it proposes nothing. Mail Claude never gets, and codes and passwords, stay hidden as ever.
- **The conversation:** there is one, kept when you close Mail; ⋯ › New conversation starts over. It needs [Claude Code](../../docs/claude.md).
- **A picture:** paste one with ⌘V (a screenshot) or drop one on Claude, and it goes with your message ([more](../../docs/claude.md#claude-beside-an-apps-own-work)).

### Sorting into folders

- **Dragging in:** drag mail into one of your folders, and that sender's mail goes there from then on: what is in the inbox from them now moves along, and new mail from them goes straight there as it arrives, unread but without a notification. ⌘Z takes back the move and the rule.
- **Dragging back:** dragged back to the inbox, the sender's mail comes to the inbox again. Into another of your folders, it goes there instead. Archive and Trash leave the rule as it is.
- **Why it's there:** in one of your folders, a line under the subject says why a message is there, with Stop. `m` moves the open thread (or the selected ones) to one of your folders, a new one or the inbox and has All mail from its domain (shop.fi takes mail.shop.fi too; not for gmail.com and the like) and Stop sorting.
- **Renaming:** a double click on one of your folders, or F2 on it after Tab, renames it, on the server too; its rules follow the new name.
- **Deleting:** ⌫ or `d` on one of your folders after Tab deletes it, after asking: it is synced first, its mail goes back to the inbox, unannounced, its rules end, and it is deleted on the server too. Only if every message made it back: a server out of reach, mail on the server Mail hasn't fetched yet, or a folder inside it (Offers/2025) leaves it as it is, with the reason.
- **The rules:** Settings (⌘,) › Sorting lists the account's rules, each with Remove (⏎ or ⌫; ⌘Z brings it back).
- **Sorting:** Mail sorts new mail on this computer, as it arrives: while it is off, new mail waits in the inbox, on your phone too, and is sorted at the next sync. The rules are kept in `~/.config/nightmail/rules.json`. A sort that was cut off can be tried again within an hour: its undo then takes back both tries.
- **Channels:** an account whose `isyncrc` syncs each folder by a channel of its own (Gmail, iCloud) gets a channel for each new folder in Mail's own `~/.config/nightmail/isyncrc-folders`, never in `isyncrc`, which stays as you wrote it; renaming the folder renames it, deleting the folder takes it away again. One with `Patterns *` and `Create Both` needs none. mbsync reads one file, so Mail's sync joins the two (`nightmail sync`); a plain `mbsync -a` leaves those folders out.

### New mail

- **Notifications:** new mail in the inbox gets a notification with Reply, Reply with Claude, Archive and Delete, also with Mail closed. More than three at once come as one. The notification is Nightdrive's default rule for `mail.inbox`: `nightdrive rules mute default:mail.inbox` turns it off, and a rule of your own with `--instead` replaces it, say an alarm for one sender (docs/signals.md).
- **Fetching:** inbox mail arrives within seconds (IMAP IDLE); the other folders, and a server without IDLE, sync every 5 minutes. ⌘R fetches now; a turning icon beside Mail's name shows a fetch in progress.
- **The notmuch hook:** notmuch's post-new hook runs `nightmail notify`, which sorts new mail by your rules first. A hook of your own is left alone: add `nightmail notify` to it.
- **Signals:** Mail is on the signal bus ([docs/signals.md](../../docs/signals.md)), so a rule can act on mail: `nightdrive rules add mail.new --if 'from contains matti' --alarm 'Matti replied'`, or ask Claude for it in a sentence. Mail that Access › Mail keeps from Claude isn't among the signals Claude reads.
  - `mail.new` for each new message in any folder but Spam and Trash (`from`, `name`, `to`, `subject`, `thread`, `folder`, `account`).
  - `mail.inbox` for each one Mail notifies you of (unread in an inbox after your rules, `name`, `from`, `subject`, `thread`).
  - `mail.sent` for what you send, and `mail.filed` when your sorting rules move a new message into a folder (`from`, `subject`, `folder`).
  - `mail.sync.failed` when a fetch fails, and `mail.send.failed` when a message you send doesn't go (`to`, `subject`, `account`, `error`). Its notification, with only the writing window open, is a default rule: `nightdrive rules mute default:mail.send.failed`, or a rule of yours with `--instead`.
  - With Calendar, `calendar.invitation` when an invitation comes (its README › Signals).

### Watches

- **Watching:** tell Claude what it is waiting for ("wake me when Liisa answers, or in 2 hours anyway"). Its `mail_watch` tool registers the mail it waits for, any notmuch query: a reply in a thread, mail from an address, a HelpScout or Slack notification. When that mail arrives, the session is woken with what Claude asked for and what came. The session can be closed meanwhile.
- **The card:** Nightdrive's card asks you to allow each watch, and shows which session it wakes and its time-out.
- **Checking:** a watch is checked after each fetch, so it wakes within seconds. It wakes once and is then gone. Mail that was there already, your own sent mail and mail Access › Mail keeps from Claude never wake it.
- **Waking:** the waking is a message to Claude as `nightdrive schedule` sends one: a running session gets it typed into its window, a closed one is resumed, and nothing runs while the screen is locked. Mail in Spam or Trash doesn't wake it.
- **Watches:** `nightmail watch list` shows the watches, and `nightmail watch cancel ID` stops one. Each is a rule on `mail.new` (`mail-ID` in `nightdrive rules list`), its time-out the rule's expiry: whichever comes first acts, once.

## Settings

⌘, (or Launcher › Settings › Apps › Mail) opens them, on three pages:

- **General:** whether writing and message windows float or are tiled, how messages show at first (`t` switches while reading), and what is shared with Claude when it writes a reply.
- **Signature:** the account's, a few lines: ⏎ edits it, and Esc, ⌘⏎ or leaving it saves. It is kept in `account.conf` as `signature`; Mail puts the `-- ` line above it itself, and signs with a changed one at once.
- **Sorting:** the account's sorting rules ([Sorting into folders](#sorting-into-folders)).

Tab goes to the pages and back, 1–3 picks one. The signature and the rules are those of the account on show. General's are kept in `~/.config/nightmail/settings.json`.

## Setting up an account

Mail reads the mail that mbsync has fetched into `~/Mail` and notmuch has indexed, and sends through your provider's SMTP server. These steps set up one account; each command can be run as it is, after putting your own values in place of the examples (you@example.com, mail.example.com, the account name `example`).

Claude can do them with you: Mail's first start, before an account, offers Set up with Claude, which opens Claude Code in a terminal to go through them a step at a time and then offers to add more accounts. `nightmail setup` does the same, and so do Welcome to Nightdrive, Launcher › System › Set up Nightdrive, and asking Claude to set up Nightdrive Mail by this page. Your password goes only into the login keyring, by a command you run yourself.

1. Mail comes with Nightdrive; on an install without it, `nightdrive apps install mail` installs it: notmuch, isync (mbsync), libsecret (secret-tool) and zenity, and it says what is still missing. Many providers want an app password for mail apps (Gmail, iCloud, Fastmail): make one in the provider's account settings first.

2. Put the password in the login keyring, so it is never in a file (it asks for the password):

```
secret-tool store --label="Mail: you@example.com" service mail.example.com user you@example.com
```

3. Tell mbsync where the mail is: `~/.config/isyncrc`. The inbox goes in a folder named `INBOX`, and the others keep the server's names:

```
IMAPAccount example
Host mail.example.com
Port 993
TLSType IMAPS
User you@example.com
PassCmd "secret-tool lookup service mail.example.com user you@example.com"

IMAPStore example-remote
Account example

MaildirStore example-local
Path ~/Mail/example/
Inbox ~/Mail/example/INBOX
SubFolders Verbatim

Channel example
Far :example-remote:
Near :example-local:
Patterns *
Create Both
Expunge Both
SyncState *
```

4. Tell notmuch where the index is: `~/.config/notmuch/default/config` (write your name and address):

```
[database]
path=Mail
[user]
name=Your Name
primary_email=you@example.com
[new]
tags=unread;inbox;
ignore=.mbsyncstate;.uidvalidity;.mbsyncstate.journal;.mbsyncstate.new;.mbsyncstate.lock
[search]
exclude_tags=deleted;spam;
[maildir]
synchronize_flags=true
```

5. Fetch the mail and index it. The first time takes a while with a big mailbox:

```
mkdir -p ~/Mail/example
mbsync -a
notmuch new
```

6. Tell Mail how to send: `~/.config/nightmail/account.conf`.
   - `sent` and `drafts` are the folders under `~/Mail` that mbsync made (a copy of each sent message goes there, and the next sync uploads it).
   - `signature` is optional: its further lines are indented, it goes under what you write after a `-- ` line Mail adds, and Settings (⌘,) edits it.
   - `suggest-model` is optional too: the Claude model that writes replies (sonnet by default).
   - Mail checks the server's certificate when it sends, as mbsync does when it syncs, so nothing goes out to a server whose certificate isn't valid. A server with a self-signed certificate can't be used for sending: mbsync and the inbox watch trust the one in the account's `CertificateFile` in `isyncrc`, sending doesn't.

```
[account example]
name = Your Name
address = you@example.com
smtp = mail.example.com:465
user = you@example.com
password-cmd = secret-tool lookup service mail.example.com user you@example.com
sent = example/Sent
drafts = example/Drafts
signature = Your Name
  Example Ltd · example.com
```

7. Run `nightmail enable` (or the plugin's installer again): Mail joins the apps, the notifications get their hook, new mail in an inbox comes as it arrives, and the rest syncs every 5 minutes. What is in the inbox now isn't announced as new.

8. Check it: `nightmail` opens Mail with your inbox. Send yourself a message, then `nightmail sync`: it shows in the inbox and a notification comes.

Mail finds the folders by these names: `INBOX`, `Sent`, `Drafts`, `Archive`, `Spam` and `Trash` (Archive is made the first time you archive). Runbox and Fastmail use them as they are. Where the server's names differ, map them to Mail's in `isyncrc` with a channel per folder in place of `Patterns *`: Gmail's `[Gmail]/Sent Mail`, `[Gmail]/Drafts`, `[Gmail]/Spam` and `[Gmail]/Trash`, iCloud's `Sent Messages`, `Junk` and `Deleted Messages`, Outlook's `Sent Items`, `Junk Email` and `Deleted Items`. For example:

```
Channel example-sent
Far :example-remote:"[Gmail]/Sent Mail"
Near :example-local:Sent
Create Near
Expunge Both
SyncState *
```

### More accounts

Each account gets its own folder under `~/Mail` and its own section in `account.conf`: repeat steps 2, 3 and 6 with another name in place of `example` (`[account work]`, `~/Mail/work/`, `sent = work/Sent`), then `mbsync -a` and `notmuch new`.

- Mail finds an account's mail by its folder (the one `sent` is in, or `maildir = …`), shows the first account in the file when it opens, and remembers the one you looked at last.
- In notmuch's config, `primary_email` is one of your addresses and `other_email` lists the rest (`other_email=work@example.com`), so replies to all leave every one of them out.

**Gmail** or Google Workspace (with an app password, if the Workspace allows them):

- `imap.gmail.com` and `smtp.gmail.com:465`, with a channel per folder in place of `Patterns *`: `INBOX`, and `[Gmail]/Sent Mail`, `[Gmail]/Drafts`, `[Gmail]/Spam` and `[Gmail]/Trash` as `Sent`, `Drafts`, `Spam` and `Trash`.
- The names follow the language of the Gmail account (`[Gmail]/Lähetetyt viestit`, `[Gmail]/Roskakori` …): `mbsync -l CHANNEL` shows them.
- Archive is `[Gmail]/All Mail`, which holds every message, so a message deleted there is gone for good. Its channel only brings mail down and sends read marks up, and `all-mail = yes` in the account's section of `account.conf` tells Mail to copy messages out of it and never move them. Archiving is then leaving the inbox, as in Gmail:

```
Channel example-archive
Far ":example-remote:[Gmail]/All Mail"
Near :example-local:Archive
Create Near
Sync Pull PushFlags
Expunge Near
SyncState *
```

**iCloud** (with an app-specific password) is `imap.mail.me.com` and `smtp.mail.me.com:587`, with a channel per folder: `INBOX`, `Drafts` and `Archive` as they are, and `Sent Messages`, `Junk` and `Deleted Messages` as `Sent`, `Spam` and `Trash`. 

Mail sends with TLS from the start on port 465 and with STARTTLS on any other port, such as 587.

## In a terminal

| Command | What it does |
| --- | --- |
| `nightmail` | Opens Mail, or brings it forward |
| `nightmail new` | Writes a new message |
| `nightmail setup` | Sets up an email account with Claude, in a terminal |
| `nightmail settings` | Opens Mail's settings |
| `nightmail sync` | Fetches new mail now and shows it |
| `nightmail show ID`, `reply ID`, `claude ID` | A message by its notmuch id, as the notifications use them |
| `nightmail archive ID…`, `unarchive ID…`, `delete ID…` | From the inbox to Archive (and back) or Trash, as `a` and `d` do; an ID is one message's id or a thread (`thread:…`), exactly, never a query |
| `nightmail empty Spam` (or `Trash`) `[--account ID]` | Everything in Spam or Trash deleted for good, as ⌘⇧⌫ does, without asking; `--card` shows what it would delete |
| `nightmail unread`, `search QUERY [LIMIT]`, `thread ID`, `accounts` | Mail as JSON, without the window: unread threads, a notmuch search (each thread's `attachments`: true when a file is attached, as the list's paperclip), a thread's messages as text |
| `nightmail invitation ID` | A message's calendar invitation as JSON, by Calendar (`calendar invite`); `--add CALENDAR` puts it in a calendar or updates it there, `--remove` takes a cancelled one out, `--reply accept|maybe|decline` sends the answer to its organiser |
| `nightmail draft`, `draft-show ID`, `discard ID`, `draft-undo ID`, `send ID` | Drafts without the window: `draft` saves one from JSON on stdin (`{to, cc, subject, body, account}`, or a reply: `{reply_to, reply_all, body}`; `attachments`: absolute paths of files in home or /tmp, nothing hidden, at most 10 and 18 MB together), with the signature and quote; `{draft: ID, body}` writes a new version of a draft in its place, keeping its signature and quote (the one replaced goes to Trash, and `draft-undo ID` brings it back); a second draft answering the same message is refused; `send` sends one |
| `nightmail signature [ACCOUNT] [--json]`, `signature ACCOUNT --set TEXT` | An account's signature (every account's without ACCOUNT), without the `-- ` line Mail adds; `--set` writes it into `account.conf`, keeping the file's other lines and comments (`-`: from stdin, `""`: none), and an open Mail signs with it at once |
| `nightmail folders`, `folders create ACCOUNT NAME`, `folders rename ACCOUNT NAME NEW`, `folders delete ACCOUNT NAME` | Your own folders by account, as JSON; rename renames it on the server too and its rules follow; delete puts their mail back in the inbox, ends their rules and deletes the folder on the server too |
| `nightmail rules [--account ID]`, `rules remove ACCOUNT sender\|domain VALUE` | The sorting rules, as JSON; remove ends one |
| `nightmail sort [--domain] ACCOUNT FOLDER ID…`, `sort --forget ACCOUNT ID…`, `sort --undo [JSON]` | What a drag into your folder does (each ID's sender, or their domain, sorted there, and their inbox mail moved along); `--forget` what a drag back does; `--undo` takes back either, given its output (as JSON or on stdin) |
| `nightmail note list [ID]`, `note add ID TEXT`, `note edit NOTE TEXT`, `note delete NOTE` | Your own notes, with `--json` as JSON: all, or a message's or thread's; `add` on a thread writes under its newest message; TEXT `-` is read from stdin |
| `nightmail unsubscribe MSGID…` | The messages' unsubscribe links as JSON (`links`: url, kind web or mail, from header or body); only reads |
| `nightmail save-attachments [--into FOLDER] -- ID [NAME…]`, `save-pdf [--into FOLDER] -- ID` | Copies a message's attachments (all, or those named), or the message as a PDF, into a folder (Downloads by default), never over a file that is there; the PDF loads no remote images or anything else from the network |
| `nightmail enable`, `disable` | Mail among the apps, its notifications and the sync, on or off (your mail and settings stay). Run `enable` again after changing `isyncrc`. |
| `nightmail restart`, `quit`, `log` | After a change to Mail (what you are writing is saved in Drafts first), and its QML errors |

Claude Code uses these too, with Nightdrive's tools for Claude (Settings › Claude › Access › Mail). These commands in a terminal give everything.

- **It reads** and searches your mail and the invitations in it (and answers one when you allow it on the card).
- **It writes drafts**, with files attached from the folders Access › Apps and files lets it use, or /tmp. Asked again, it writes a new version of the reply's draft, keeping your changes to it, never a second draft.
- **With Undo**, it archives, saves attachments or a message as PDF (in those folders), sets an account's signature, makes and renames your own folders and sorts senders into them, or stops sorting one.
- **Your notes** come to it with their thread, and it searches by them. It adds, edits or deletes one ("note on this that I paid it today") when you allow it on the card, with Undo.
- **Only after you allow it** on Nightdrive's card, which shows exactly what goes out, it sends, deletes, empties Spam or deletes one of your folders: a message Claude reads can't send or delete anything.
- **Access › Mail › *Mail Claude never gets*** keeps senders, domains and tags from it whole (`maija@example.com`, `bank.fi`, `tag:health`): that mail, and mail you sent them, isn't in its unread, searches or threads, nor your notes on it, nor its notifications in the latest notifications. Empty at first.

Needs: notmuch, isync (mbsync), an IMAP account; Claude Code for Claude's replies
