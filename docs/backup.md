# Backup

`nightdrive backup` backs this computer up once a day with [restic](https://restic.net) to a place of your own: a
server over SSH, an S3 or B2 bucket, or a folder on another disk. restic encrypts everything on this computer before it
leaves, keeps the history as snapshots and sends only what changed.

Sync is not a backup: Hub, iCloud or Jottacloud carry a deletion or a broken file to every device. A backup keeps the
version from before, somewhere else.

## Setting it up

**Settings › Backup › Set up backup…** asks the place in a terminal, and installs restic if it isn't there. Or by hand:
`sudo dnf install restic`, then give it a repository:

```sh
nightdrive backup setup sftp:backup-box:/laptop     # an SSH host from ~/.ssh/config, a folder of its own per computer
nightdrive backup run                               # the first backup now (long); the rest go by themselves
```

Setup makes the repository, puts a new password in the keyring and prints it once: **save it in your password
manager**, as nothing in the backup can be read without it. It turns on the daily backup, too: the first starts an
hour later unless you run it sooner, so look over what it leaves out (below) before then.

- **A repository made before** (a new computer, a reinstall): `setup REPO --existing` asks for its password.
- **The password from your password manager** instead of the keyring: `--password-cmd "op read op://Private/Backup/password"`.
- **Other folders than your home**: `--path /srv/data` (again for more), or `path =` lines in the settings.

A [Hetzner Storage Box](https://www.hetzner.com/storage/storage-box/) suits it: turn SSH on, make a sub-account for
backups only (so nothing that mounts your files can delete them), give it a host in `~/.ssh/config` (`Port 23`) and
add your key with `ssh-copy-id -s -i KEY.pub HOST`. A sub-account writes only under `/home`:
`sftp:backup-box:/home/laptop`. The timer backs up with no one at the screen, so its key can't ask for a passphrase or
an agent's approval (1Password's): give the host a key of its own without one (`IdentityFile`, `IdentitiesOnly yes`).

## Is it working?

**Settings › Backup** in the launcher says when the last backup was, where it goes and what to do if something is wrong.
It reads only this computer, so it opens at once, away from home too. From there:

- **Back up now** runs in the background; the page shows how far it is, and you can close it.
- **Daily backup** on or off, and when the next one is.
- **Kept backups**: the list as of the last run (Enter copies an id for `restore`).
- **What is left out…** opens the file, and **Files that couldn't be read** lists them.

The top bar shows a red box with a cross only when the last try failed or there has been no backup in 3 days; a click
opens the page, as a click on the notifications does. Out of reach for less, or no backup in 3 days because you turned the daily one off yourself, shows nothing there.

## Getting a file back

In [Files](../plugins/files/README.md#previous-versions), `V` (Previous Versions…) on a file or folder lists its earlier
versions: look at one, restore it beside the present one, or replace it. A deleted file is in its folder's versions.

In a terminal:

```sh
nightdrive backup versions ~/Documents/budget.md     # the backups where it differs, newest first
nightdrive backup versions ~/Documents --at 1a2b3c4d # what the folder had in that one
nightdrive backup fetch 1a2b3c4d ~/Documents/budget.md   # back, beside the present one (--into FOLDER: elsewhere)
```

`fetch` never writes over a file: a taken name gets the backup's date. With `--json` both print an object a line, as
they go. Everything at once (a new computer) is `restore`, below.

## What it does

- **Once a day.** The timer looks every hour and backs up when the last good backup is 20 hours old, so a laptop asleep
  at night or away from home is backed up at its next chance.
- **Out of reach isn't an error** (a laptop on a train, a disk not plugged in) until no backup has gone through in 3
  days: then you get a notification. A folder to back up that isn't there (a typo in `path =`, a disk unplugged) is:
  the rest is backed up, and the notification names it, once a day until it is back.
- **A watch apart from the timer**: at the day's first unlock (or login), if the last backup is 3 days old, a
  notification says so, and whether the daily timer is running, at most once a day, and not while the timer runs
  and its failing run tells you itself. With the timer turned off yourself (`timer off`, `setup --no-timer`), once a
  week. `nightdrive rules mute default:backup.stale` turns it off.
- **What it leaves out** is in `~/.config/nightdrive/backup-excludes.txt` (caches, the trash, Flatpak and Steam,
  Garage's VMs, Podman's images but not its volumes, downloaded speech and language models; yours to edit), and other
  disks and network mounts always. The file is written once: a later default doesn't change yours.
- **The programs installed** are listed in the backup, as the programs themselves aren't in it: your dnf packages in
  `~/.local/state/nightdrive/backup/programs/dnf.txt` and the Flatpak apps in `flatpak.txt` beside it, a name a line,
  as `dnf install` and `flatpak install` take them. They go along with other folders than your home (`path =`) too.
  Web apps and plugins come back with the home folder. `/etc` isn't backed up.
- **What it keeps**: 7 daily, 8 weekly, 24 monthly and 10 yearly snapshots, pruned weekly (`keep-daily =` … in the
  settings). Each computer's own, and each set of paths apart, so computers sharing a repository (even of the same
  name) never prune each other's. Monthly, 5 % of the data is read back to check it.
- **The Hub's machine** backs up `~/nightdrive-hub-backup`, the Hub's own nightly copy, rather than its live data
  ([Hub](hub.md) › Backup and restore).
- **On the signal bus**: `backup.done`, `backup.failed` and `backup.stale` ([Signals](signals.md)), so a rule can act on them ("after the
  backup, put the computer to sleep").

## Commands

```sh
nightdrive backup status [--json]           # the last backup, the next one, what runs now, what is wrong
nightdrive backup run [--background]        # now (--json for the result)
nightdrive backup snapshots [--json]        # the backups kept (--cached: as the last run saw them, no network)
nightdrive backup unreadable [--json]       # the files the last backup couldn't read
nightdrive backup excludes                  # the path of the file of what is left out
nightdrive backup restore TARGET            # this computer's latest backup into an empty folder (SNAPSHOT TARGET for another)
nightdrive backup restore TARGET --include ~/Documents/Taxes
nightdrive backup check [--read-data 100%]  # read back and verify the data
nightdrive backup timer on|off
nightdrive backup watch [--json]            # the watch's check now: warns if the last backup is 3 days old
nightdrive backup restic mount ~/mnt        # restic itself on this repository: browse every snapshot as folders
```

A restore puts the files under their full path in the target (`TARGET/home/you/Documents/…`): move what you need from
there. The settings are `~/.config/nightdrive/backup.conf`, and they stay with this computer.
