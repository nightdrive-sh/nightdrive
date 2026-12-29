# Contacts

Your contacts from iCloud, Google or another CardDAV server, kept in sync both ways with your phone. Mail completes addresses from them and the Launcher finds them. They are kept on your computer, so they open at once and are there offline too.

![Contacts: the list by name, and one person's card](contacts.jpg)

## Using it

| Keys | |
| --- | --- |
| `?` | Contacts' keys |
| ↑ ↓ or `j` `k` | Move in the list |
| `gg` ⇧G or Home End | The first, the last contact |
| ← or `h` | To the sidebar, where ↑ ↓ `j` `k` move and → `l` come back |
| `Space` ⇧Space | Scroll the card |
| `/` or ⌘F | Search names, companies, addresses and numbers (040 123 finds +358 40 123 too); `Esc` clears it |
| `1`–`9` or Ctrl+↑ Ctrl+↓ | A row of the sidebar |
| ⌘B | Hide or show the sidebar |
| `Tab` ⇧Tab | Between the sidebar and the list or card |
| `Enter`, `l` `o` or → | To the card, where ↑ ↓ `j` `k` move by a line; ← `h` or `Esc` back to the list |
| `Enter`, `l` or `o` on the card | Write to an address, open a link, copy the rest |
| `c` | Copy the line |
| `w` | New email to them |
| `n` or ⌘N | New contact |
| ⌘E or `e` | Edit |
| `d` or `Delete` | Delete, after asking |
| ⌘R | Read the contacts again |
| ⌘, | Settings: sort by first or last name (`F`, `L`), the accounts, Sync now (`S`), Add an account with Claude (`A`) |
| Mouse back, or two fingers to the right on the touchpad | Narrow window: back to the list |

- All contacts shows each person once: their cards in iCloud and Google (the same name, and a number or address in common) are one. Under it each account has its own, with its groups.
- They are kept as vCard files in `~/.local/share/contacts`, a folder per account, and vdirsyncer syncs them every 30 minutes. A change you make here goes to the server at once.
- After a restart, an update or a crash Contacts opens where you were: the account or group, the contact and the scroll. Closed by you it opens on the same account or group.
- iCloud keeps photos apart from the card: the sync fetches them, cut as chosen on the iPhone. Until then the initials show.

## Mail and the Launcher

- In Nightdrive Mail, To and Cc complete from your contacts first. Beside a sender's address, a button opens their card, or adds them.
- The Launcher's search (⌘Space) finds people by name, company, email address or number. `Enter` shows their card in the Launcher: `Enter` on a number or address copies it, on an email address writes to them (⇧Enter copies). Settings › Launcher › Include contacts leaves them out.

## Editing

- The labels (mobile, home, work…) take your own too (Custom…). The birthday is written your region's way (Settings › Region): 3.5.1980, or 3.5. without the year (5/3/1980 and 5/3 in the US). The photo keeps the middle square, 512 pixels at most.
- ⌘S (or ⌘⏎) saves, `Esc` leaves, asking first if something changed. A new contact goes in the account the sidebar is on; with several accounts, the editor's top line picks another.
- An edit you haven't saved yet is kept when the window closes or crashes: Contacts opens the editor with it next time.
- A person whose cards in several accounts show as one is edited a card at a time; `Delete` deletes them all.
- Saving writes only what you changed: whatever else the card holds (an iPhone's related names, Google's own fields) stays. Offline, the change goes at the next sync.
- If the phone changed the same contact meanwhile, the two are merged a field at a time; a field both changed keeps this computer's. That holds while the editor is open too: a change a sync brings in then stays, unless you changed the same field.

## Setting up an account

Contacts reads your accounts from `~/.config/contacts/accounts.conf`, one section each, and signs in with an app password kept in the login keyring.

Claude can do these steps with you, a step at a time in a terminal. Contacts' first start offers it (Esc puts it aside, and Settings' Add an account offers it again), and so do Welcome to Nightdrive (Launcher › System › Set up Nightdrive) and `contacts setup`. Your password goes only into the login keyring, by a command you run yourself. Without Claude, Welcome shows the steps one at a time.

1. Contacts comes with Nightdrive. If you removed it, install it again (Launcher › System › Install › Recommended › Contacts, or `nightdrive apps install contacts`): it installs vdirsyncer, python3-vobject, libsecret (secret-tool) and ImageMagick (for iCloud's photos).

2. Make an app password for Contacts in your account's settings, as mail apps need:
   - iCloud: [account.apple.com](https://account.apple.com) › Sign-In and Security › App-Specific Passwords.
   - Google: [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) (it needs 2-Step Verification; a Google Workspace account needs its admin to allow app passwords).

3. Put the password in the login keyring, so it is never in a file (it asks for the password):

```
secret-tool store --label="Contacts: you@icloud.com" service contacts.icloud.com user you@icloud.com
```

   For Google, `service carddav.googleapis.com`. If Nightdrive Mail already reads the same account with an app password, that one does for contacts too: skip this step and use Mail's `password-cmd` (from `~/.config/nightmail/account.conf`) in the next.

4. Tell Contacts about the account: `~/.config/contacts/accounts.conf`. The name in the section (`icloud` here) is the account's folder under `~/.local/share/contacts`: a-z, 0-9, `-` and `_`.

```
[account icloud]
type = icloud
address = you@icloud.com
password-cmd = secret-tool lookup service contacts.icloud.com user you@icloud.com

[account work]
type = google
address = you@example.com
password-cmd = secret-tool lookup service carddav.googleapis.com user you@example.com
```

   Another CardDAV server (Fastmail, Nextcloud, Runbox…) is `type = carddav` with its address as `url = https://…`; `address` is then the user name you sign in with. An address book others see too (a family's or a team's) gets `shared = yes`: Claude then asks on screen before each change to it.

5. Fetch the contacts and see how many came: `contacts sync`, then `contacts accounts`.

6. Run `contacts enable` (or the plugin's installer again): Contacts joins the apps, and the sync runs every 30 minutes from then on. It skips its round while the login keyring is locked.

Google's CardDAV with an app password works, but Google's own documentation asks for OAuth. If Google ever stops taking it, vdirsyncer's `google_contacts` with an OAuth client of your own is the way left.

## Claude

With Nightdrive's tools for Claude on (Settings › Claude › Access › Contacts), Claude can search your contacts and read a card, add people and change their cards.

- **What it sees:** the name and the parts of a card you tick in Access › Contacts. Company, job title, email addresses and phone numbers are on at the Normal level; street addresses, birthday, web addresses and the note only if you turn them on.
- **Masked:** card numbers, codes and passwords in the note, company, title and nickname. What is off isn't searched or looked up either.
- **Limits:** a search needs a word of at least two characters (a number three digits) and gives at most 25 people. Searches and cards give it at most 100 different people an hour. On Normal, reading asks you each time.
- **Claude's calls only:** `contacts find` and `contacts card` in a terminal give everything.

- Claude adds a person ("save this signature's details") and changes a card ("Matti's new number"): a field replaced, lines added or removed, the note only added to. It writes only the parts Access gives it, every card of the person at once (one per account), and the server gets it at once.
- Each change shows a notification with Undo. Undo puts the cards back only while they are as Claude left them, so it never overwrites an edit made since, here or on the phone.
- An account with `shared = yes` in `accounts.conf` asks on screen every time. Adding someone whose name is in the account already is refused, so it doesn't make a second card by mistake.

## Signals

Contacts sends `contact.added`, `contact.changed` and `contact.removed`, each with the card's `id`, `name`, `account`
and `by`: `user` for the window's edits, `sync` for what a sync brought from the server (the phone, iCloud's site), for
rules ([Signals](../../docs/signals.md)): "when a contact is added on my phone". A newly added account's cards don't
count, and one sync sends at most 20.

## In a terminal

| Command | What it does |
| --- | --- |
| `contacts` | Opens Contacts, or brings it forward |
| `contacts search TEXT` | Opens Contacts on what a search finds |
| `contacts show WHO` | Opens the card of WHO: an email address, a number, or a card's id |
| `contacts new [NAME] [EMAIL]` | A new contact in the editor, with these filled in |
| `contacts settings` | Opens the settings: the order, the accounts, Sync now, Add an account |
| `contacts sort [first\|last]` | Sorts the list by first name (the default) or last name (Anna Virtanen under V); alone, says which (`--json`). A company without a last name goes by its name |
| `contacts people` | Everyone as JSON (names, numbers, email and street addresses), as Mail and the Launcher read them |
| `contacts find QUERY` | The people a search finds, without the window (`--json`; `--limit N`, 25 by default) |
| `contacts card WHO` | WHO's whole card, without the window: a card's id (as `find` gives it), an email address or a number (`--json`) |
| `contacts add`, `update ID` | Adds a contact or changes a person's cards from JSON on stdin, without the window: Claude's tools (`--json`; `lib/claude_edit.py` has the fields) |
| `contacts restore UNDO` | Undoes an add or update by the id it printed, while the cards are as it left them |
| `contacts setup` | Sets up an account with Claude, in a terminal |
| `contacts sync [NAME…]` | Syncs every account's contacts both ways now (or these accounts'), then fetches iCloud's new photos |
| `contacts accounts` | The accounts and how many contacts each has here |
| `contacts enable`, `disable` | Contacts among the apps and the sync every 30 minutes, on or off (your contacts and accounts stay) |
| `contacts restart`, `quit`, `log` | After a change to Contacts, and its QML errors |
| `contacts vdirsyncer …` | vdirsyncer with Contacts' config, for a closer look |

Needs: vdirsyncer, ImageMagick, an iCloud, Google or CardDAV account
