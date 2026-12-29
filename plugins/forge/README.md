# Forge

3D printing without a slicer to learn: a model in, its material, how many, Print. Your prints stay in a library, and the same one comes out again with one key. Don't know where to start or what to do? Just ask Claude. Or describe what you need, and [Claude designs it](#designing-with-claude) for you to print.

![A print's page in Forge: the Nightdrive logo in 3D on the bed, its material, copies and Print](forge.jpg)

## Setting up the printer

Forge prints through [OctoPrint](https://octoprint.org/download/), which runs on a computer the printer is connected to by USB: a Raspberry Pi, or any computer at home. It has the profile of one printer so far, the Creality Ender-3 V3 SE: don't print with another, as the file is made for that one.

1. In OctoPrint, open Settings › Application Keys, type `Forge` as the name and click Generate.
2. In Forge, press ⌘, and give it OctoPrint's address (`http://192.168.1.20:5000`) and the key, then Enter. Forge tells at once whether OctoPrint answers. The key goes to your keyring, and from there only to that address.
3. Switch the printer on. Forge connects OctoPrint to it when you print.

A camera in OctoPrint is optional: with one, Forge shows the bed before and during a print, and keeps a picture of what came out.

On an OctoPrint installed with pip rather than OctoPi (on Fedora, say), a USB camera needs a streamer: `sudo dnf install ustreamer`, then run `ustreamer --device=/dev/video0 --format=MJPEG --encoder=HW --host=0.0.0.0 --port=8080` as a systemd user service (`Restart=always`). In OctoPrint's Classic Webcam settings, give `http://127.0.0.1:8080/?action=snapshot` as the snapshot address: Forge on another computer asks the same port on OctoPrint's host.

If OctoPrint runs on a computer with Nightdrive, install Forge on that one too and give it the same address and a key: it then keeps the computer from sleeping while the printer prints or a print waits for its time, whoever began it. The screen still turns off. [Keep Awake](../keep-awake/README.md)'s cup in the top bar tells why, if you have it.

## Using it

| Keys | |
| --- | --- |
| Hyper D | Open Forge |
| `?` | Forge's keys |
| `n`, ⌘N or a drop on the window | Add a model |
| `Enter` | Open a print; on its page, print it |
| `j` `k`, `+` `-` | On its page: the material, and how many; its infill, supports, way up, size and mirror are under them |
| ⇧M | A material's values for every print in it: see [Materials](#materials) |
| Right click on a material, Menu or ⇧F10 | Its menu: Edit values…, Duplicate, Rename, Delete, Reset to default |
| ⌘J in the library or on a page | Talk it over with Claude before printing: see [Claude beside your models](#claude-beside-your-models) |
| `f` | On a print's or template's page: the model alone, full screen. Drag or the arrows turn it, `w` `a` `s` `d` fly (`q` `e` down and up, ⇧ faster), `0` looks at all of it, Esc goes back |
| `p` | Print again with the same settings |
| `3`, or History in the sidebar | Every print there has been: Enter opens its model, `p` prints it again, Space (or a click on the picture) shows its photo big |
| `H` on a print's page | Its own prints in History; Esc there shows them all |
| `s`, ⇧↑ ⇧↓, ⌘A, then `p` | Mark several and print them together |
| `t` | The templates; `e` on a print made from one changes its text or sizes |
| `n` in the templates, ⌘J in one | Design your own with Claude, or have it change one |
| `t` before it prints | When it is to be ready: `7`, `7:30` |
| ⇧S | Cancel the print that waits for its time |
| `r`, `d` | Rename, or to the trash (⌘Z undoes) |
| ⌘G, ⌘⇧G | Group… the marked prints (or the picked one); Ungroup a group's row, or take prints out of theirs |
| `x`, `v` (⌘X, ⌘V) | Cut the marked prints (or the picked one); in a group's list `v` moves them into it, in the library out of their group. `c` copies nothing: a print's copies are on its page |
| Right click, Menu or ⇧F10 | Group…, Move to group, Ungroup: see [Groups](#groups) |
| Space, ⇧S | While it prints: pause or go on, and stop for good |
| `w` | Claude watches the print, or stops: before it prints, or while it does. See [Claude watches the print](#claude-watches-the-print) |
| ⌘, | Settings: the printer, the prints' folder, the quiet hours and what happens when Claude sees a failed print |
| Mouse back, or two fingers to the left on the touchpad | Back to the library from a print, a template or a group |

![The library, with the first of six prints on the printer](forge-library.jpg)

- **Any model:** STL, 3MF, OBJ and STEP files, and the zip they came in.
- **No slicer to learn:** Forge turns a model the right way up, makes one that doesn't fit smaller, and adds a brim or supports where it needs them.
- **Templates** (`t`): a name tag, a box, a hook or a cable holder from a few fields; for anything else, [ask Claude](#your-own-model-with-claude).
- **Size and mirror** a print, its file left as it is.
- **Several models on one plate,** each with its own copies.
- **Nothing sent unchecked:** Forge asks whether the bed is empty and the filament the right one: only you can see it.
- **[Ready at a time](#ready-at-a-time):** say when it should finish instead of starting it now.
- **In the top bar and on your phone:** how far the print is and the time left, with the camera, Pause and Stop.
- **History** of every print with its photo and how it came out; type a print's name in the Launcher to print it again or open it.
- **Where you were:** after a restart, an update or a crash Forge opens on the same print or template, its fields as you typed them, scrolled as it was. Closed by you it opens on the same row of the sidebar, from its top.

![Forge's menu in the top bar while it prints](forge-menu.jpg)

### Materials

A material's row on a print's page shows its nozzle and bed temperatures. ⇧M (or Edit values… in its right-click menu) changes its values for every print in it: the nozzle and bed and their first layer, the fan, flow, most flow and retraction. ⏎ saves, ⌘R is Reset to default.

- **Your values** show in the accent colour, beside the profile's, which never changes.
- **The first layer** follows its nozzle and bed.
- **Every computer slices the same,** from the shared settings.
- **A print's own values,** through Claude or `nightforge set`.
- **A material of your own** (PLA+), made from one there is.

### Groups

The parts of one whole (a case's lid and base halves, its locks) can be one row in the library: mark them, right-click and Group… (or ⌘G). The name offered is the beginning their names share.

- **One row** with its parts' count, how many are printed and their time; open it for the parts.
- **Add and take out** prints with the menu or a drag; ⌘Z undoes it.
- **Search** finds the parts inside groups too, each with its group's name.
- **From Claude:** files you drop that are parts of one whole come in as a group.
- **Your prints are in ~/Prints,** a folder each, the group kept with them.

### Ready at a time

Press `t` in "Ready to print?" and type when you want the print, and Forge starts it by itself in time. A print that would finish in the quiet hours (23–7, ⌘, changes them) is offered for their end: "Finishes 3:10. Start at 5:00, so it is ready at 7:00?" Enter takes it, `n` prints now.

- **Leave the printer on and the bed empty;** if it can't start, a notification says why.
- **The printer's computer starts it** when Forge is on it, and the one you set it on may sleep.
- **After a restart** it goes on once you have logged in.
- **One print waits** at a time.

### Claude watches the print

Claude can keep an eye on a print through the printer's camera, and pause it when it fails. It's off until you turn it on for a print: tick **Claude watches it** before printing (`w`), press `w` on the Printing page, pick it in the top bar's menu, or ask Ask Claude to "watch the print".

- **A look every 10 minutes** after the first layer: one camera picture and the model's go to Claude.
- **A sure fault pauses the print** and raises an alarm, with Go on and Stop; Claude never stops a print itself.
- **Not sure,** or the picture too dark to see: a notification, and the print goes on.
- **About 2,000–3,000 tokens a look,** counted on the print's page.

## Your own model with Claude

Press `t`, then `n`, and write what you need: "a headphone hook for the edge of my desk, which is 28 mm thick". Claude designs it, and it comes on the bed with its sizes as fields, usually in one to four minutes. Change the fields by hand, or say what should be different ("a thicker arm", "back to the one before") and Claude changes it. Then Enter prints it, as any template.

- **Show it:** a photo of where it goes, a sketch or the broken part goes with what you write.
- **Few questions:** Claude asks only for a measure it can't do without, and makes fields of the rest.
- **Tried before you see it:** at each field's limits, on your bed and through the slicer.
- **Best for** holders, boxes, adapters and spare parts; not figures.
- **A template of Forge's,** changed with ⌘J into one of yours.
- **Sandboxed:** Claude never starts a print, and works only in the template's folder.

## Claude beside your models

⌘J, or the robot in the corner, in the library or on a print's page opens Claude beside it, about the print picked or open, or about all the marked ones together. Ask what you would ask someone who prints: "will it fit", "will PLA hold this in a car", "which way up", "does it need supports", "can these go on one plate". Claude sees each model's size, pieces, choices, the ways it could lie with their overhangs, what Forge changed, its picture, and your printer's bed and materials.

- **A card of changes** to accept: material, infill, supports, way up, size, mirror, copies.
- **Your own material** from a filament's label.
- **Scale it in your own words:** "to fit Schleich horses".
- **Split, cut and join:** a file's parts apart, one too big for the bed in halves, or back into one print.
- **Pictures and files** to talk over before they are added.
- **Claude elsewhere** follows a print and looks through the camera.
- **Only proposes:** no commands, files or web, so it can't print or change anything itself.

## Details

- **Files:** it takes STL, 3MF, OBJ and STEP files, and the zip they came in. Files' Open with has Forge for them too.
- **Made ready:** Forge turns a model the right way up, makes one that doesn't fit smaller, and adds a brim or supports where it needs them. The print's page says what was changed.
- **Templates:** without a model of your own, press `t`: a name tag, a box with a lid, a hook and a cable holder are made from a few fields. Settings (`e`) opens them over the model, and the 3D view follows as you type. Enter prints it, ⌘Enter only puts it in the library. The models are made by [OpenSCAD](https://openscad.org), which Forge's installer puts in.
- **Infill, supports and way up** are Forge's own until you choose them on the page: the designer's or the profile's infill, supports where parts hang in the air, and the way that leaves the least hanging. A way up you choose is a side of the model as its file has it.
- **Size** is a percentage of the file's own: the file stays as it is, and the print is laid out and sliced at that size. The page offers a few steps; Claude or `nightforge set NAME scale 120` (or `width 50`, in mm as it lies on the bed) gives any other. One too big for the bed is still made smaller.
- **Mirror** makes a left-hand version of a right-hand model: left to right, or front to back, its way up kept. The file stays as it is; `nightforge set NAME mirror x` (`off` takes it away).
- **A plate:** marked models go on one plate, each with its own copies, brim and supports, in one material (Forge asks when theirs differ). One that has no room stays marked for the next plate. The plate is a print of its own in the library, so `p` prints it again, also when its models are gone.
- **The top bar** shows how far the print is and the time left, only while there is one; its icon breathes slowly while it prints. A print begun on OctoPrint's own page shows within a minute.
  - Its menu has the camera's picture (opened again, it shows the last still with its age until a new one comes), Pause, Claude's watch and Stop.
  - A right click on the icon goes on to the next of what it can show: the percent only, the time left only, the time to the half hour ("1½ h"), the icon alone, and back: the same on all your machines.
- **[Companion](../../docs/companion.md)** on the phone or iPad has a Forge card on its home while there is a print, with the percent and time left: it opens the camera, the time, the layers and the heat, with Pause and Stop.
- **While you're away:** a print goes on with Forge closed, or with this computer asleep when the printer is on another one. When it is ready you get a notification that asks how it came out, and a message in Inbox if you were away.
- **History** lists every print, the latest first: the finished print's photo (or the model's picture), when and how long, material and copies, how it ended (Done, Stopped, Failed, Printing) and what you said of it.
  - A model sent to the trash in Forge (or with `nightforge trash`) stays there as deleted.
  - The photo is the camera's last still before the print ended, so a print lifted off the moment it is done is still in it. A print from before Forge kept a photo of each shows the model's picture, but its latest finished one the last photo.
- **A print's page** lists its latest few prints under Printed (the day, how long, how it ended and the photo); All in History shows only its own there.

### Your materials

- **Yours** show in the accent colour, on the row and in the editor, with the profile's value beside it. Forge's profiles themselves never change.
- **A first layer** you leave alone moves with its nozzle or bed: PLA at 195 °C has its first layer at 200 °C, as the profile's is 5 °C hotter.
- **Sliced again:** the open print is sliced again at once. Your values are in the shared settings, so every computer that prints to the printer slices the same.
- **A print's own values:** a print can have values of its own too, through Claude or `nightforge set`: they show under Its own settings on its page, each with the default it overrides, and ✕ gives one back.
- **A material of your own** (PLA+ for a filament that wants it hotter) is made from one there is: Duplicate in its menu asks the copy's name ("PLA copy") and opens its values, or `nightforge material new "PLA+" --from pla nozzle=235 bed=65`.
  - It starts with the values the one it was made from has, and is sliced with its base's profile and its values over it.
  - Yours come after PLA and PETG. Rename and Delete in the menu are only theirs: PLA and PETG can't be renamed or deleted.
  - Its prints keep it when it is renamed. Deleted, they go back to its base (PLA), with their own values kept, on every computer; Delete says how many first.

### Groups of parts

- **The group's row** shows how many parts it has, how many have been printed and the time they all take. A click, `l`, → or ⏎ opens a list of only its parts; the ‹ before its name, `h`, ← or Esc goes back. Library in the sidebar (or `1`) always goes to the library itself, with the group's row picked.
- **Adding and taking out:** Move to group in the menu, or a drag onto the group's row, adds a print to it; Take out, or a drag onto the ‹ before the group's name, takes one out; so do `x` on the marked prints and then `v` in the group's list, or in the library. Ungroup (⌘⇧G on its row) takes the group apart and its prints stay; ⌘⇧G on prints in a group takes them out. `r` renames a group. ⌘Z undoes each.
- **From Claude:** when files you drop on Claude are parts of one whole, its card adds them as one group named for the whole; a part of a whole that has a group goes in it. One part alone gets none.
- **The group** is kept in each part's own folder, so it goes along when the library is copied or backed up.
- **Your prints** are in ~/Prints, a folder each: the model, the plate (`plate.3mf`, which any slicer opens) and the history. They stay there if you remove Forge, and so do the printer's address and key.

### Ready at a time, in detail

- **Before it starts:** leave the printer on and the bed empty. Forge doesn't start if something else was printed meanwhile, or the printer is off or has an error: you get a notification that says why.
- **Which computer:** with Forge on the printer's computer, that one starts the print and stays awake for it, and the computer you set it on may sleep: with Companion on the printer's computer too, the phone still hears when it is ready. Without, the one you set it on does both: keep it on. The window's foot says which.
- **A restart:** after a restart it goes on once you have logged in. A start missed by more than 15 minutes is left out, and you are told.
- **Waiting:** one print waits at a time. Until then its file is in OctoPrint's `forge` folder, and while the printer's computer prints it, a small `end.…` file there says which computer tells its end.

### Claude watches, in detail

- **Looking:** Forge looks once the first layer is done, then every 10 minutes (sooner after a doubt, or once a paused print goes on). Each look sends one camera picture and the model's picture to Claude, with nothing else.
- **A sure fault:** when Claude is sure the print has failed (it came loose, spaghetti, the nozzle printing in the air), Forge pauses it and raises an alarm. The notification has **Go on** and **Stop**. Claude never stops a print itself.
- **What a sure fault does:** Settings (⌘,) › When Claude sees a failed print chooses: pause and sound an alarm, pause, or only tell you (`nightforge guard sure alarm|pause|tell`). A rule can do more with the signals: see [Signals](#signals).
- **Tokens:** a look takes about 2,000–3,000 tokens of your Claude plan. The Printing page, History and the print's page show how many looks there were and their tokens. It needs [Claude Code](../../docs/claude.md), signed in, and a camera in OctoPrint.

### Designing with Claude

- **A picture** goes with what you write: paste one with ⌘V (a photo of where it goes, a sketch, the broken part) or drop an image on the pane. It shows under the field until you send it, and Claude sees it.
- **Questions:** Claude asks first only for a measure without which it wouldn't fit. The rest it assumes, tells you, and makes a field of.
- **Tried first:** it tries every model before you see it: at each field's limits, on your printer's bed, through the slicer, and by looking at it. It can't try a fit or how much it holds: the first print does.
- **Good for** holders, boxes, adapters and spare parts. Figures and other sculpted shapes don't come out well this way: add a ready model of those.
- **Forge's templates:** ⌘J, or the robot in the corner, on one of Forge's templates changes a copy of it, which is yours.
- **Yours:** they are under Yours in the templates, each with its conversation. `r` renames one (going back skips a version that differs only in its name), and `d` puts it in the trash; one asked for again afterwards begins a conversation of its own.
- **What it needs:** [Claude Code](../../docs/claude.md) with its sandbox (bubblewrap and socat), signed in; it uses your Claude plan.
- **What it may do:** Claude never starts a print. Its commands run in the sandbox, with no network and no keyring, writing only in the template's folder. Its own work there (editing the template, checking it) isn't asked; anything else it wants to change is asked in the pane. `d` waits for a running answer to stop.

### Claude's proposals

- **The card:** what it would change comes as a card that shows each value now and after. One press takes it to the print's page, which slices it again, and you still press Print. Nothing changes before that.
  - It can propose material, infill, supports, way up, size, mirror, copies, a plate of the marked ones, and any other setting `nightforge set` takes (layer height, brim, walls, top and bottom layers, infill pattern, seam, ironing, a temperature, fan, flow, retraction).
- **A material's value** (a temperature, the fan) asks first: "this print only, or PLA's default?". This print only goes under its Its own settings; PLA's default changes it for every PLA print, as the [material editor](#materials) does.
- **A material of your own** from a filament's label: "make PLA+ settings, 230–250 °C, print speed 40–100 mm/s". Claude proposes one made from PLA, picks one value inside each range and says which; its card shows each value against PLA's, and Make keeps it.
  - A print speed isn't a material's setting: its top goes in as the most flow (100 mm/s at 0.2 mm layers is about 7.9 mm³/s; thinner layers go faster), and Claude says so.
  - It can rename or delete one of yours the same way.
- **Scaling:** it can scale a model: "make it 120 %", "50 mm wide", or in your own words ("to fit Schleich horses"), when it tells you the size it aimed for and why before you accept. Its card shows the size now and after.
- **Mirroring:** it can mirror one: "make the left-hand one too" makes a new print of the same file, mirrored, beside it (in its group), and the one you have stays as it is; "mirror this one" changes it. Claude says when a model's mirror is the same shape.
- **Splitting:** a model whose file holds several parts (a base and its four key caps) can be split: ask Claude to separate them, and its card names each part, with copies for those of one shape ("Key cap ×4").
  - Split makes each a print of its own with the model's settings, in a group named for it, so the parts can be printed in different colours.
  - The model itself goes to the trash; Undo (⌘Z) brings it back and takes the parts away.
- **What it can't change:** Claude can't glue pieces into one shape, nor change the printer's own speeds or settings: it says so, and offers the nearest it can.
- **Cutting:** Claude can also cut a model in two: one too big for the bed into halves that fit ("cut it so it fits"), or a part in two colours by height ("the base red, the top white"), a material for each half.
  - Its card shows the cut on the model, the halves drawn apart, with each half's size and whether it fits.
  - The halves lie as cut, in a group named for the model; the model goes to the trash, and Undo brings it back.
  - PrusaSlicer's cut closes the cut faces, so it must be installed.
- **Joining** is the opposite: mark two or more prints, or right-click a group, and pick **Join into one print**, or ask Claude ("put the clicker back together").
  - A split's parts go back where the whole had them, with its way up, size, mirror and copies, so it is the same model again.
  - Other prints lie side by side as their pages have them, one copy each, to print as one.
  - The joined prints go to the trash, and Undo brings them back.
- **A picture:** paste one with ⌘V, or drop one on Claude, and it goes with your message: where the print goes, a part it must fit. It shows under the field until you send it, and Claude sees it. Pictures only: Claude here can't open other files.
- **Model files:** drop model files on Claude, or press ⌘O there, to talk them over before they are added; its card then adds them with their settings. A print added so opens that conversation on its page, with its words and the card of what it added, until it has one of its own.
- **What a card added** (files, a plate) stays in the conversation as a card of the print: its picture, size and print time. A click opens its page.
- **The conversation:** each print, each set of marked ones and each set of files has its own conversation, kept until ⋯ New conversation. A print renamed keeps it; one put in the trash and added again starts afresh.
- **Materials elsewhere:** Claude elsewhere (Ask Claude, a terminal) can see the materials, and make, rename and delete one of yours too, with Undo on its notification, under Settings › Claude › Access › Forge.
- **Following a print:** Claude elsewhere can follow a print too: ask "is the print going well?" and it sees its progress, layer, time left and heat, looks through the camera and says what it sees, or how the last print went. It can pause the print and go on with it, each allowed on screen first; stopping one for good stays yours. "Watch the print" turns on [Claude watches the print](#claude-watches-the-print) (with Undo).
- **What it can do:** Claude has only these: reading the models and proposing. No commands, files or web, so it can't print or change anything itself. Settings › Claude › Access › Forge turns it off. It needs [Claude Code](../../docs/claude.md), signed in, and uses your Claude plan.

## In a terminal

| Command | What it does |
| --- | --- |
| `nightforge`, `nightforge open FILE…` | Opens Forge, or adds models in it |
| `nightforge add FILE` | A model into the library |
| `nightforge plate NAME NAME… [--material pla]` | Several on one plate, as a print of its own; `print` prints it |
| `nightforge templates` | The templates and their fields |
| `nightforge design` | What the window does with Claude: `new`, `check`, `versions`, `back`, `rename`, `trash`, `chat` |
| `nightforge chat open NAME…`, `--file FILE…` | Claude beside prints, or files before they are added: its id, for `chat ID say -- TEXT`, `show`, `offers`, `accept OFFER` |
| `nightforge make name-tag text=Anna size=14` | A print from a template; `change NAME size=20` changes it later |
| `nightforge list`, `show NAME` | The library, or one print with its history |
| `nightforge split NAME`, `--part Base=1 --part "Key cap=2"` | A model's separate pieces by kind (pieces of one shape are one kind); with `--part`, each part a print of its own in a group (`--group`), the model to the trash |
| `nightforge cut NAME x\|y\|z MM`, `--name Base --name Top` | The halves of a cut at MM from its left, front or the bed, as it lies at its chosen size; with two `--name`, each a print of its own (`--material` twice, `--down`, `--group`), the model to the trash |
| `nightforge join NAME…`, `--group GROUP` | Prints as one model and one print (`--name`, `--material` when theirs differ), them to the trash; a split's parts go back where the whole had them |
| `nightforge group GROUP NAME…`, `ungroup GROUP`, `groups` | Prints into a group (`--name NEW` renames it), the group taken apart (`--print NAME` takes one print out), and the groups with how many parts are printed |
| `nightforge set NAME`, `set NAME KEY VALUE` | A print's settings, or one changed for it alone: `set hook layer_height 0.12`, `brim 5`, `nozzle 195` (for the material it has), `scale 120`, `width 50` (mm, its scale made so), `mirror x` (or `y`, `off`). `default` gives it back to the material's or Forge's |
| `nightforge material show pla`, `material set pla nozzle 195 bed 55`, `material reset pla [KEY]` | A material's values for every print in it, as its editor sets them |
| `nightforge material new NAME --from MATERIAL [KEY=VALUE …]`, `material rename MATERIAL NAME`, `material delete MATERIAL` | A material of your own; `material` alone lists them all with Forge's own. MATERIAL is its id (`pla-plus`) or name (`"PLA+"`) |
| `nightforge history [--json] [--limit N] [--print NAME]` | Every print there has been, the latest first, a deleted model's too; `--print`: one model's |
| `nightforge print NAME [--copies N] [--material pla]` | Prints it; asks about the bed first (`--yes`: it is empty). `--infill 30`, `--supports on`, `--down left`, `--scale 120`, `--mirror x` choose them (`auto`: Forge's own), as `slice` does |
| `nightforge print NAME --ready 7` | The same, started later so that it is ready at 7; `cancel` cancels it |
| `nightforge quiet 23-7`, `quiet off` | The hours in which no print finishes without asking |
| `nightforge status [--last]`, `pause`, `resume`, `stop` | What the printer does, and the print on it; `--last`: how the latest print went when none is under way |
| `nightforge guard [on/off]`, `guard sure alarm/pause/tell`, `print NAME --guard` | Claude's watch over the print under way (or one waiting to start), and what a sure fault does |
| `nightforge camera FILE`, `camera --json` | The camera's picture now, into a file or as base64 |
| `nightforge view NAME`, `again NAME` | Opens Forge on a print, or on printing it again |
| `nightforge printer ADDRESS`, `library FOLDER` | The settings, without the window |
| `nightforge install`, `uninstall` | Forge among your apps, or out of them (your prints stay) |
| `nightforge help` | Everything else |

`status`, `list`, `show`, `plate`, `templates`, `design`, `chat`, `make`, `change`, `group`, `ungroup`, `groups`, `split`, `cut`, `join`, `set`, `material` and `materials` take `--json`; `list --json` gives each print's `group`.

## A template of your own

A template is an OpenSCAD file. Yours are in the library, each in a folder of its own: `~/Prints/Templates/shelf-hook/template.scad`. Its first lines are its name, what it is, its icon (a [Lucide](https://lucide.dev/icons) name) and what a print of it is called. Its fields are the variables before `/* [Hidden] */`, written as for OpenSCAD's Customizer. Copy one of [Forge's own](templates) and change it. Forge prints it the way up it is drawn.

Your own run apart from the rest of the computer ([bubblewrap](https://github.com/containers/bubblewrap)): they see no files of yours and no network, so one you got from somebody else can't either. `include`, `use` and `import` of other files don't work in them. A print keeps a copy of the template it was made from, so it stays the same when you change the template or delete it.

## Signals

On the signal bus ([docs/signals.md](../../docs/signals.md)), so a rule can act on them: `nightdrive rules add forge.print.done --notify '{name} is ready'`.

- `forge.print.started`, `forge.print.paused`, `forge.print.done`, `forge.print.failed` and `forge.print.missed` (one that was to start by itself and didn't), each with the print's `name`.
- `forge.watch.failed` and `forge.watch.unsure` (what Claude's watch saw, in `says`), with the print's `name`.
- `forge.printer.state`, whose `busy` is true while something is on the printer.

With Companion's notifications on ([docs/companion.md](../../docs/companion.md)), a print that is ready, failed or was stopped also comes to the phone while nobody is at the computer:

- It comes from the computer the print was started on, as soon as that one knows: keep it awake until the end.
- The exception is a print that waited for its time and was begun by the printer's computer. If the computer you set it on sleeps through the end, the printer's computer tells the phone about a minute and a half later, when its own Companion has the phone (and nobody is at it), and the other one doesn't tell that phone again on waking.

## Troubleshooting

- **A template makes no model:** Forge was installed before it had templates, without OpenSCAD: `sudo dnf install openscad`.

Homepage: https://octoprint.org
Needs: a printer on OctoPrint; PrusaSlicer and OpenSCAD (its installer puts them in); Claude Code for designing your own models
Keys: Hyper D
