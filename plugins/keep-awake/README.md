# Keep Awake

Keeps the computer awake while you need it: watching, presenting, a long download. No screensaver, lock, screen-off or sleep, for a few hours or until you turn it off.

![Keep Awake's menu in the top bar: until turned off, or for an hour to eight](keep-awake.jpg)

- The coffee cup in the top bar is lit while Keep Awake is on. A click opens its menu: until turned off, or 1, 2, 4 or 8 hours. A right click turns it on or off.
- In the Launcher: Tools › Keep Awake (or type awake or caffeine).
- Closing the lid doesn't put the computer to sleep either, but choosing sleep yourself still works. Logging out turns it off.
- The cup lights by itself while a program needs the computer awake, and its menu says why: "On while Forge prints Pipe hook". Then it only doesn't sleep, not even when you choose Sleep or close the lid; the screen still turns off and locks. Your own switch is apart from it: neither turns the other off.

## In a terminal

| Command | What it does |
| --- | --- |
| `keep-awake on` | Keep awake until turned off |
| `keep-awake on 90` | Keep awake for 90 minutes |
| `keep-awake off` | Back to the usual idle times |
| `keep-awake status` | Whether it's on, until when, and which programs hold it |
| `keep-awake hold NAME WHY [MIN]` | For a script: no sleep for `MIN` minutes (15), and longer when it asks again. `WHY` goes on from "On while" |
| `keep-awake release NAME` | Lets go of it |

It's a systemd inhibitor: `systemd-inhibit --list` shows it as Keep Awake.

Claude can tell whether it's on, and turn it on or off (Settings › Claude › Access › Keep awake): a notification with Undo, which goes back to how it was.

Its state is on the signal bus as `keep_awake` (`on`, `until`, `held`; [docs/signals.md](../../docs/signals.md)), so a rule can act when it turns off: `nightdrive rules add keep_awake --if 'on eq false' --notify 'Keep Awake is off'`.

Needs: nothing to install (systemd-inhibit comes with systemd)
