# Home

Your home from Home Assistant in a window of its own, and only what you choose: no list of every entity Home Assistant has, just your own groups (a room, a floor, whatever belongs together), each a page of its lights, buttons, heating, blinds, locks and sensors, live as they change. Launcher › Home shows the same groups, to switch from the keyboard without opening the window.

![Home: the Home page with its chips, a light, a scene, the heating, a lock, blinds and a slider, and the Doors section below](home.jpg)

## Using it

| Keys | |
| --- | --- |
| Hyper H | Open Home |
| `?` | Home's keys |
| ↑ ↓ or `j` `k` | The group, or what is on its page, above or below (`gg` `G` Home End: first, last); `1`–`9` the group by its place in the sidebar, Ctrl ↑ ↓ the one before or after, from its page too |
| ⌘K | Go to a group: a few letters of its name, `Enter`. Or to anything on a page, by its name there |
| → `l` `o` or `Enter` | From the groups to the group's page, where `h` or Esc come back; Tab goes both ways |
| `Enter` or Space | Turn it on or off, run it, lock or unlock it, open or close it |
| ← → | Dim or brighten, colder or warmer, a step down or up (⇧← ⇧→ the lowest, the highest) |
| `o` | Open the lights under several as one, or a closed section |
| `t` | A light's colour and warmth |
| `a` | All the group's lights off, or on when all are off |
| `w` | How wide a tile is: as 1–5 cards or the whole section; on a section's name, how wide its column is |
| `n` or ⌘N | Add a light, or anything else, from Home Assistant: type to find it |
| `m` or a right click | Change what is picked, its section or the page: a right click opens it at the pointer, with Look (a tile, a row or a long slider) and Take it off the page |
| ⌘⇧N | New group |
| `r` | Rename the group, or what is picked (its name in Home only; empty gives back Home Assistant's) |
| `d` | Remove the group from Home, or take what is picked off its page (⌘Z puts it back) |
| ⌘Z ⇧⌘Z | Take back the last change of the groups, whichever it was, and make it again |
| ⌥↑ ⌥↓ | Move it up or down, into the next section too; a group in the sidebar, under the next heading too |
| ⌥← ⌥→ | Move it into the column beside, a tile along its line first; a chip along the row under the page's title (↑ from the first thing on the page goes to the row) |
| ⌥⇧ and an arrow | Move the whole section of what is picked |
| ⌘J | Arrange the pages with Claude, or hide it |
| ⌘B | Show or hide the groups |

In a section shown as cards, the arrows and `h` `j` `k` `l` go from card to card, and `−` `+` dim and brighten. `h` and `l` also go to the column beside.

- The first time it opens, Home makes a group of each of Home Assistant's areas, with its lights (a light with no area goes to the one its name begins with). From then on the groups are yours, and making or removing one changes nothing in Home Assistant: a light added in Home Assistant later comes into Home only when you add it.
- A click on a light's bulb or name turns it on or off; its slider, or the wheel over it, sets its brightness. Several lights as one (also a Hue room or zone, or Home Assistant's light group) show the average of the lights that are on. The groups' numbers say how many of their lights are on.
- Drag a light, or anything else on a page, to another place in its section, into another section (a closed one by its heading), or onto a group in the sidebar, which makes the light that group's. Esc lets go, ⌘Z takes it back. Several lights as one stay in their group.
- What Home Assistant can't reach shows as Unavailable, and what it no longer has as Not in Home Assistant: take that off with `d`.
- Your groups are in the shared settings (`home.json`), so `nightdrive sync` gives every computer the same ones. Removing Home leaves them there, for when it comes back.

## What a page can have

| | |
| --- | --- |
| Lights | Brightness, and colour and warmth for those that have them; several as one, its lights under it (`n` › All its lights as one, then `m` to choose which) |
| Switches | Switches, fans, on/off helpers |
| Buttons | Scenes, scripts, buttons |
| Sliders | Numbers, in their own limits |
| Heating | The temperature now, and the target with − and + |
| Sensors | The reading, with the last 24 hours as a small curve if you like (`m`); one that counts up (kWh, m³) also as a bar for each of its last 7 days, with today's count as its number. Rest the pointer on a bar, or press `−` `+`, for another day's |
| Covers | Blinds, garage doors, gates: open, stop, close |
| Locks | Lock, unlock |

### Sections and blocks

- **Sections:** a page can be split into sections (`m` › New section), each with a name, as rows or cards, and closed until opened if you like.
- **Cards** fill the section's width: as many abreast as fit, or three a third each when they fit on one line. A shorter line under a full one keeps its columns.
- **A block's look** can be its own, whatever its section's (`m` › Look): a tile (a card), a row, or for a light or a slider a long slider across the section. A sensor also chooses there between its value, its curve and its days.
- **Width:** a tile can be 2–5 cards wide, or the whole section (`w`, or `m` › Width). Its slider or curve grows with it, and in a narrow window it is as wide as fits.
- **A light you add** joins the group's own, which `a` and the group's number mean, unless it is another group's: then it is only shown here too.

### Groups in the sidebar

- **An icon:** a group can have an icon of its own in one of the theme's colours (`m` › Icon…; `Tab` goes to the colours), also in Launcher › Home.
- **Headings** over groups in the sidebar: `m` › Heading in the sidebar. Groups beside each other with the same one share it.
- **Where you were:** after a restart, an update or a crash Home opens on the same group, scrolled and unfolded as it was. Closed by you it opens at the top of the same group.

Drag a group in the sidebar to another place: a line shows where, and it comes under the heading there, or under none over the first heading and on the free space below the groups. ⌥↑ ⌥↓ do the same a step at a time.

### Rows and columns

Sections stand in rows, and each row has columns of its own, from one to six: three beside each other, then one over the whole page, then two. A column holds one section or several on top of each other, and can be wider than its neighbours (2 : 1).

- Drag a section by its name, or by the handle at its left when it has none: to a column's side for a new column, over or under another section, or between two rows for a row of its own. A line shows where it lands.
- `m` has the same: Move…, New column beside, New section under it, New row under and The column's width….
- By keys, on a section's name: ⌥← ⌥→ go into the column there and, at the next press, out of it to a new one; ⌥↑ ⌥↓ go up and down the column, then out to a row of its own. With ⌥⇧ from anything in the section.
- A row is as high as its tallest column. Where a column would be narrower than about 280 px, its row shows fewer abreast and the rest under them; the page itself doesn't change.
- A section without a name goes away when the last thing in it does, and an emptied column or row with it.

### Chips

A row of small chips under a page's title shows what you want to see at a glance: a temperature, whether the door is locked, the alarm. `n` › Chip… (or `m` › Chip…) adds one: a sensor, a lock, a cover, heating (its temperature now) or an alarm panel.

- What needs a look is in yellow: a lock that isn't locked, an open door, window or gate, smoke, gas or a leak, a battery at 15 % or less, an alarm going off.
- A chip only shows. A click picks it and nothing more; lock and open from the thing's own tile.
- `m` or a right click: Name… (shown before the value; without one, rest the pointer on it), Icon…, Remove. Drag it along the row, or ⌥← ⌥→.

## Taking a change back

Home keeps the last 50 changes of your groups on this computer, yours and Claude's, also over a restart. ⌘Z takes them back one by one and says what each was. A change touches only its own groups, and one whose group has changed since (on another computer, say) isn't taken back, so nothing newer is lost: ⌘Z says so and stops there. `nighthome layout versions` lists the changes, and `nighthome layout back ID` takes back an older one.

## With Claude

Claude can arrange the groups for you: ⌘J, or the robot in the page's corner, opens it beside the page. Say "bring every room into the sidebar, the most important lights first"; it asks when your request leaves something open, such as which lights matter. It sees what your pages can have and how they are now, and changes groups, sections and what is in them; you see it in the window at once, and ⌘Z or the notification's Undo takes it back. Everything can be done by hand too.

- A group it makes is a card in the conversation, with its icon, lights and sections; a click opens it. A group it changes gets none.
- The conversation in the window can only read and change the pages: it has no commands, files, web or devices. It goes on from where you left it, until ⋯ › New conversation. It needs Claude Code; without it the button isn't there. Ask Claude and any Claude Code session can arrange the pages too.
- Hard to say which tile? Take a screenshot of it, paste it with ⌘V in the field (or drop a picture on Claude), and it goes with your message ([more](../../docs/claude.md#claude-beside-an-apps-own-work)).

- Arranging switches nothing: that stays behind Nightdrive's card ([Home Assistant](../home-assistant/README.md)). Claude may put a lock or a door on a page, but opening it asks you all the same, and Claude can't take that question away.
- What it may do is in Settings › Claude › Access › Home Assistant: Read shows it your pages, Modify lets it change them. Without Presence and location it doesn't see the sensors that tell whether anyone is home, nor an alarm panel (armed away says it too); one you put on a page is only "something" to it, which it can move but not remove.

It can lay out rows and columns as you describe them: "at the top three columns with all the lights, under them one slider over the whole width for all of them, and under that three columns with the heating, the blinds and the sensors". Heights it can't set, nor a section beside two rows: it says so, and offers the nearest.

## Opening asks first

Locking and closing happen at once. Unlocking and opening always ask, with Home Assistant's own name for the door, and so does a scene, a script, a switch or a button that may open or unlock something: by what it does, as far as Home Assistant tells, or by its name (door, gate, lock). No page can turn that off.

A script Home Assistant doesn't let Home read (one written in YAML outside its editor, or with a token that isn't an admin's), or one that acts on a whole device or area or runs a command, asks too. If you know it opens nothing, answer Run, and don't ask again: that is kept on this computer only, and `m` takes it back.

## Setting up

Home talks to Home Assistant through the [Home Assistant](../home-assistant/README.md) plugin, with its addresses and token: installing Home installs that plugin first if it isn't set up. An ordinary user's token is enough.

## In a terminal

| Command | What it does |
| --- | --- |
| `nighthome rooms` | The groups (the commands call them rooms) and their lights, as JSON |
| `nighthome devices` | Everything a page can have, with its area, as JSON (`lights`: the lights alone) |
| `nighthome on ID…`, `off ID…` | Turn lights on or off |
| `nighthome bright PCT ID…` | Set their brightness, 0–100 |
| `nighthome do ID ACTION [VALUE]` | Use anything else: `on`, `off`, `run`, `set N`, `open`, `close`, `stop`, `lock`, `unlock`. What opens prints its question and does nothing (exit 5) without `--yes` |
| `nighthome room add NAME` | A new group (`rename`, `remove`, `move`, `glyph` and `colour` change one: `nighthome room` says how) |
| `nighthome light add ROOM ID` | A light into a group (`remove`, `rename` and `move` too) |
| `nighthome section …`, `block …` | A page's sections and what is in them: either word alone says how (`section put ROOM SECTION right TARGET`: a new column beside another) |
| `nighthome chip …` | The row of chips under a page's title: alone it says how |
| `nighthome devices --by-area` | What a page can have, by area, without states (`--search TEXT` finds sensors too) |
| `nighthome layout show` | All the pages as JSON, with their `rev` |
| `nighthome layout set`, `check` | Change them from JSON on stdin (`{rev, pages, order, remove}`), all of it or nothing; `check` only tries it. Both say where the sections land at three widths (`shown`) |
| `nighthome layout versions` | The last changes; `back [ID]` takes one back, `again [ID]` makes it again |

Needs: the Home Assistant plugin, set up
Keys: Hyper H
