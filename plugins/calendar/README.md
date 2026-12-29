# Calendar

Your iCloud and Google calendars on your computer: the month, the week, the day or the days ahead in a window of its own, searchable, kept in sync every 15 minutes, with the events' reminders as notifications. You add, change and delete events in the window, repeating ones too, with the `calendar` command, or by asking Claude.

![Calendar's week, with the sidebar of calendars](calendar.jpg)

## Using it

| Keys | |
| --- | --- |
| `?` | Calendar's keys |
| ← → or `h` `l` | Previous, next day |
| ↑ ↓ or `k` `j` | A week back, on |
| PgUp PgDn or `[` `]` | Previous, next month, week, day or the agenda's 30 days |
| `t` | Today |
| ⇧M, ⇧W, ⇧D, ⇧A | Month, week, day, agenda |
| `/` or ⌘F | Search |
| `Enter` or `o` | Open the day's first event (a click opens any); in the agenda or a search, the one picked (↑ ↓ or `j` `k`) |
| `gg` ⇧G or Home End | The first, the last event in the agenda or a search |
| `n` or ⌘N | New event on the day picked (also New, or a double click on a day or in the week's hours) |
| `j` | Join the open event's meeting: Teams, Google Meet, Zoom, Webex (also Join on it) |
| `e` | Edit the event open (also Edit on it) |
| `d`, `Del`, `⌫` or ⌘⌫ | Delete the event open, or the one picked in the agenda or a search, after you say yes (also Delete on it) |
| ← → on a recurring event | Whether Edit and Delete are for this time or every time (also the switch on it) |
| `Tab` ⇧Tab | To the sidebar and back: there ↑ ↓ `j` `k` pick a calendar |
| `1`–`9` or Ctrl+↑ Ctrl+↓ | A calendar of the sidebar, or All calendars |
| ⇧C | The colour of the calendar picked (also its palette in the sidebar, or a right click on it) |
| ⌘R | Sync now |
| ⌘, | Settings: the reminders, the notification before a meeting, and the Google accounts (`⌫` removes one) |
| ⌘B | Hide or show the sidebar |
| ⌘J | Claude beside the calendar (also the robot at the top right); again, hides it |

- **Month, week, day or agenda,** each a key away, and `/` searches half a year back and ahead.
- **Reminders** come as notifications with the window closed too, with Open and Snooze.
- **Invitations** in Mail add to the calendar with a click, and their updates follow.
- **Meeting links** in an event's place and notes are a click away.
- **Repeating events,** changed this time or every time.
- **Today's events** in the top bar's clock menu, and New event in the Launcher.
- **Nothing lost:** an event not yet saved, or changed by a sync meanwhile, is kept.

## Your calendars

- **iCloud**: Calendar uses the account you set up in Contacts (its README › Setting up an account): the same app password in the login keyring, nothing more to do. Your Reminders lists aren't shown (Tasks is for those).
- **Google**: a Google account's calendars, read and written, sign in with OAuth through a client of your own (Google reviews an app before it may read anyone's calendars).
- **Google, the client:** in [Google Cloud](https://console.cloud.google.com/), make a project (in your Workspace's organisation, if you have one) and enable APIs & Services › Library › **CalDAV API**; in Google Auth Platform, set Audience to **Internal** (a Workspace account: no review; External in testing mode signs you out every 7 days) and add the `…/auth/calendar` scope under Data access; under Clients, create a **Desktop app** client.
- **Google, signing in:** Settings (⌘,) › Add Google account takes your address and the client's ID and secret, or `calendar google NAME you@example.com` asks for them; the secret goes into the login keyring, the sign-in opens in the browser, and the token is kept in the keyring, never in a file.
- **Google, once signed in:** it syncs, and a calendar you had by its private address that the account has becomes the account's, with its name and colour, so nothing shows twice.
- **Google, signed out:** Settings shows whether each account is signed in (Google signs you out when you change its password or take the access back): Sign in, or `calendar google NAME`; Remove (`calendar google NAME --remove`) takes the account's calendars off this computer, not off Google.
- The holidays and the other calendars Google makes are read only; `name CALENDAR-ID = Work` in `[google NAME]` renames one (your main calendar's id is your address).
- **A calendar by its address** (read only; for Google, its Settings › Integrate calendar › Secret address in iCal format): `calendar subscribe NAME`, which asks for the address without showing it and keeps it in the login keyring, never in a file: anyone with the address can read the calendar. Its colour: `color = #4F8FE6` in its section of `~/.config/calendar/calendars.conf`, or pick one in the window.
- **Another CalDAV server** (Fastmail, Nextcloud…): give its CalDAV address in Calendar's own `~/.config/calendar/calendars.conf`, for a Contacts account of `type = carddav`:

```
[account work]
caldav-url = https://caldav.example.com/
```

- In the same file, `read-only = yes` in an account's section makes its sync only download, and `read-only = Family, Work` keeps Calendar from adding to or deleting from those calendars. `shared = Family` (or `yes`, the whole account) marks the calendars others see: Claude asks on Nightdrive's card every time before adding to them, as what it adds goes to those people too. `off = yes` leaves the account's calendars out.

## Claude beside the calendar

⌘J, or the robot in the window's top right corner, opens Claude beside the calendar: "find three two-hour slots for work this week", "move the dentist to next week", "what clashes in January?", "plan the week from my tasks". It knows the view, the days on show and the calendar picked.

![Claude's proposals, faint in the week, and their card](calendar-claude.jpg)

- **Proposals you see** in the calendar, faint, before anything changes.
- **You accept each change,** or all of them, and Undo takes them back.
- **It says what follows:** a repeating event, invited people, a shared calendar.
- **Only proposes:** it can't write, send mail or run commands, and Access applies.

## Claude

With Nightdrive's tools for Claude on (Settings › Claude › Access › Calendar), Claude can read your calendars and events (with their meeting links) and whether your Google accounts are still signed in, add or change an event (its reminder too: "remind me an hour before") or give a calendar its colour (you can undo each from the notification), and delete one after you allow it on Nightdrive's card.

It can make an event repeat, and change or delete one time of a recurring event or every time; nothing in a read-only calendar. Changing an event asks on the card the first time in each calendar, and every time in or out of a `shared` one.

The first event Claude adds to a calendar asks on the card, and once you allow it, Claude adds to that calendar without asking; a `shared` one asks every time, and a refusal remembers nothing. `nightdrive mcp access allowed` lists the calendars allowed so, and `nightdrive mcp access forget calendar_add` makes them all ask again (or `forget calendar_add "Family (icloud/family)"`, one of them).

## Signals

Calendar sends, for rules ([Signals](../../docs/signals.md)): `calendar.event.starting` with each reminder (`minutes`
until the start; also with the notifications off), `calendar.reminder` with each reminder notification that shows (its
`text`, `meeting`, `kind`: `reminder` or `join`), `calendar.event.started` and `calendar.event.ended` at a timed event's start and end, and
`calendar.event.added`, `changed` and `removed` with `by`: `user`, `claude`, or `sync` for what came from the server.

Each has the event's `title`, `start`, `end`, `calendar` and `uid`. With Mail, `calendar.invitation` (`title`, `from`,
`start`) when an invitation comes.

"10 minutes before a meeting, turn on Do Not Disturb", "when a meeting is moved,
tell me". A start or end that passed while the computer slept sends nothing.

## Details

- **A new or edited event:** `Tab` moves between its fields, `Enter` or Ctrl+Enter saves it, `Esc` leaves it.
- **Days and times** in an event are shown and typed the way Launcher › Settings › Region writes them (5.11.2026 and 9:30, or 11/5/2026 and 9:30 AM); 2026-11-05 and 930 are read too, and a day without its year (5.11.) is this year's.
- **Picking a day:** a click into a day's field, or `↓` there, opens the month to pick from: the arrows move a day or a week, `PgUp`/`PgDn` a month, `Enter` picks, `Esc` closes it. The end moves with the start. Weeks start on the region's day (Sunday in the US). It goes in a calendar that isn't read only (below), the one you used last.
- **Not saved yet:** an event you haven't saved yet is kept when the window closes or crashes: Calendar opens its editor with it next time. `Esc` throws it away.
- **Where you were:** after a restart, an update or a crash Calendar opens on the same view, day, event and scroll. Closed by you it opens on this month, with the same calendar picked.
- **Reminders:** an event's reminder (its alarm, set here or on the phone) comes as a notification at its time, also with the window closed: Open shows the event, Snooze brings it back in 5 minutes, and Join, for an event with a meeting link, opens the call.
- **A meeting's Join:** an event with a meeting link also gets a notification with Join a minute before it starts, unless its own reminder comes then; Settings turns it off. One missed while the computer slept or was off comes when it wakes, if the event hasn't ended yet; more than three at once come as one notification.
- **An event's reminder:** a new or edited event's Reminder picks one (an all-day event's: 9:00 on the day or the day before); changing it replaces the alarms the event had, even two the phone set.
- **Reminders' settings:** Settings (⌘,) turns them off, or gives a timed event without one a reminder before it (none by default).
- **Reminders as a rule:** the notification is Nightdrive's default rule for `calendar.reminder`: `nightdrive rules mute default:calendar.reminder` turns it off, and a rule of your own can replace it (docs/signals.md).
- **The top bar's clock menu** lists today's events under the month; a click opens one in Calendar.
- **The Launcher's search** (⌘Space) has a New event row that starts one. With Settings › Launcher › Include calendar events on (off by default) it also finds the next 30 days' events by title or place, one line each, and `Enter` opens one here.
- **Invitations** in Mail (an `.ics` in a message) show as a card there, with Add to calendar; an update to one you added offers Update, a cancellation Remove (Mail's README › Details). An update or cancellation older than the event in your calendar, or from another organiser than its own, offers neither: the card says so.
- **What an invitation brings:** only the event's own fields are kept: not the sender's alarms (your reminder, or the default in Settings, applies), attachments or links. An update keeps the reminder you gave the event, and the calendar it is in.
- **Answering an invitation:** Accept, Maybe and Decline on the card answer the organiser, and the event keeps your answer.
- **Links:** an event's place and notes show their web links clickable: a click opens one in the browser. An invitation's long addresses show short, and Outlook's and Teams' `Join the meeting<https://…>` as the words alone. An event with a meeting link, in its URL, place or notes, has Join (`j`), which opens the call in the browser.
- **The day view** (⇧D) is the week's hours for one day, wide enough for each event's time and place beside its title.
- **The agenda** (⇧A) lists the 30 days from the day picked that have events, under Today, Tomorrow and the days' names.
- **Search** (`/`) finds the events whose title, place or notes have every word you type, half a year back and ahead of today, in the calendar picked in the sidebar. `↓` or `Enter` goes to the results, `/` back to the words, `Esc` leaves.
- **A narrow window:** the buttons show as icons, and below about 500 px the month or week shows as a list of its days; the day keeps its hours.
- **Editing** keeps what Calendar doesn't show (invitees, the phone's own fields); another calendar moves the event there.
- **Editing and syncs:** an event a sync changed while you edited it isn't saved over: the editor says so, and you open it again. An edit made offline that a phone also changes before the next sync is lost to the phone's.
- **Read only and deleting:** one in a read-only calendar isn't changed or deleted here: the card says so. A deleted event goes from the server too, and the window has no undo for it (a change of Claude's you accepted has one).
- **Repeating events:** a new or edited event's Repeat makes it repeat (every day, weekday, week, two weeks, month or year), Until ends it on a day (empty: no end). A recurring event shows at each of its times; its card says how it repeats and asks which times Edit and Delete are for.
- **This time or every time:** this time changes or deletes that one only (it keeps its calendar and the repeat); every time changes them all, and moving the time you opened moves each by as much (an hour later, or to Wednesdays). Only what you change is changed: a time changed on its own keeps its changes.
- **The phone's own repeats:** a rule the phone made that Repeat can't say (the second Tuesday) shows as its own choice in Repeat and stays as it is.
- **A calendar's colour**, picked with ⇧C, is one of the theme's colours, or its own again (the one its server gives). It is kept on this computer, in `~/.config/calendar/colors.json`, so a sync doesn't change it, and your phone keeps its own. ⌘Z or Undo just after puts the one before back.
- **Storage:** the events are kept as `.ics` files in `~/.local/share/calendar`, a folder per account and calendar, and vdirsyncer syncs them. khal reads them, recurring events and all.

### Claude's proposals

- **Proposals:** Claude only reads and proposes. What it would add shows in the calendar faint with a dashed edge, an event it would move both in its old place (struck through) and its new one, one it would remove struck through in red. Nothing is written to iCloud or Google before you accept.
- **The card** beside the field lists each change: ✓ makes one, ✕ drops it, *Accept all* makes them all, *Drop all* leaves the calendar as it was. A click on a change, in the card or in the calendar, shows its day. Ask Claude for another plan and it takes the card's place. ⇧Tab in the field goes to the card: ↑ ↓ a change, `Enter` accepts it, `d` drops it, ← → the buttons, `Esc` back.
- **Accepting:** accepted changes are made as your own: the sync takes them to the server, and Undo in the notice (⌘Z) takes back what you just accepted, all of it. A change to an event the phone changed meanwhile isn't made: the notice says so.
- **Added events:** an event you accept adding stays in the conversation as a card where you accepted it, its time and calendar as they are now: a click opens it. A move or a removal leaves none.
- **What the card says:** it says what the calendar says, not what Claude does: a repeating event's change is *only this time* or *every time*, an event with invited people says they hear of it, and a `shared` calendar's change says others see it and asks once more before it is made. A read-only calendar gets no proposals.
- **No tools that act:** an invitation can carry anyone's words, so Claude has no tool that writes, sends mail, runs commands or reads files or the web, and its links are plain text. "Plan from my tasks" reads your open tasks only when Settings › Claude › Access › Tasks lets it.
- **Access:** Settings › Claude › Access › Calendar applies: with Read at Ask, one card for each message you write; at No, the panel only says so. With Modify at No it proposes nothing.
- **The conversation:** there is one, kept when you close Calendar; ⋯ › New conversation starts over. It needs [Claude Code](../../docs/claude.md).
- **A picture:** paste one with ⌘V (a screenshot of a poster or an invitation) or drop one on Claude, and it goes with your message ([more](../../docs/claude.md#claude-beside-an-apps-own-work)).

## In a terminal

| Command | What it does |
| --- | --- |
| `calendar` | Opens Calendar, or brings it forward |
| `calendar show [DAY]`, `month`, `week`, `day`, `agenda` | Opens it on a day (YYYY-MM-DD), the month, the week, the day or the agenda |
| `calendar search [TEXT]` | Opens its search (on TEXT) |
| `calendar new [DAY]` | Opens it with a new event on DAY (or the day it shows) |
| `calendar calendars` | The calendars and how many events each has (`--json`) |
| `calendar events FROM TO` | The events from FROM up to TO, not included (YYYY-MM-DD; `--json`, `--calendar ID`, `--search TEXT`, `--limit N`); the JSON's `meeting` is the link that joins the event's call |
| `calendar add --title T --start S [--end E]` | A new event (`--calendar ID`, `--location L`, `--notes N`, `--reminder MINUTES` before the start, `--repeat daily\|weekdays\|weekly\|biweekly\|monthly\|yearly`); S and E are YYYY-MM-DDTHH:MM, or YYYY-MM-DD for all day. As JSON on stdin, `repeat` can also be `{"every": "week", "interval": 2, "days": ["MO", "TH"], "until": "2027-06-01"}` (or `"count": 10`) |
| `calendar edit CALENDAR UID` | Changes an event: a JSON object on stdin of what changes (`title`, `start`, `end`, `location`, `notes`, `move_to` another calendar, `reminder` in minutes or `null`, `repeat` as add's or `null`; `was`, the event as you read it, makes it change nothing if it has changed since); a recurring one's also `scope`: `this` with `occurrence` (that time's start, as `calendar events` gives it) or `all`. Prints the id `calendar restore UNDO` takes to put it back (`--json`) |
| `calendar invite [FILE]` | An invitation's `.ics` (stdin without FILE): what it is, and whether its event is in a calendar already (`--json`); `--add CALENDAR` puts it in one or updates the copy there, `--remove` takes a cancelled one out; `--reply ANSWER --as ADDRESS` builds the answer to its organiser, which Mail sends |
| `calendar delete CALENDAR UID` | Deletes an event here and on the server; a recurring one's `--scope all`, or `--scope this --occurrence START` for one time |
| `calendar reminders [--days N]` | Whether reminders are on, and those of the next N days (1; `--json`) |
| `calendar reminders on`, `off` | The reminders' notifications on or off (also Settings, ⌘,) |
| `calendar reminders default none\|MINUTES` | A timed event without a reminder of its own gets one MINUTES before (0, 5, 10, 15, 30, 60) |
| `calendar reminders join on`, `off` | The notification with Join a minute before an event with a meeting link (on by default) |
| `calendar snooze KEY` | A reminder back in 5 minutes, as its Snooze does (KEY from its `calendar.reminder` signal) |
| `calendar open-event CALENDAR UID [DAY]` | Opens Calendar on an event (a reminder's Open) |
| `calendar color [ID [COLOR]]` | The calendars' colours, or one's set to COLOR: a name `calendar color` lists, `#RRGGBB`, or `reset` for its server's (`--json`) |
| `calendar google NAME [ADDRESS]` | A Google account's calendars, read and written: sign in (again), sync, move its ICS calendars into it (also Settings) |
| `calendar google [--check]` | The Google accounts and whether each is signed in (`--check` asks Google; `--json`) |
| `calendar google NAME --remove` | The account off this computer: its sign-in and its calendars here |
| `calendar subscribe NAME [TITLE]` | A calendar by its private ICS address, read only |
| `calendar sync [NAME…]` | Syncs every account's calendars now (or these) |
| `calendar enable`, `disable` | Calendar among the apps, the sync every 15 minutes and the reminders, on or off (your events stay) |
| `calendar restart`, `quit`, `log` | After a change to Calendar, and its QML errors |
| `calendar vdirsyncer …`, `khal …` | vdirsyncer and khal with Calendar's config, for a closer look |

## Troubleshooting

- **Google says *admin_policy_enforced*:** a Workspace admin blocks the app. Allow it in admin.google.com › Security › Access and data control › API controls › Manage third-party app access, or its Settings › Trust internal, domain-owned apps.

Needs: vdirsyncer, khal, an iCloud account in Contacts, a Google account or a calendar's ICS address
