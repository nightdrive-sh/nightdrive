# Backup

`nightdrive backup` backs this computer up once a day with [restic](https://restic.net) to a place of your own: a
server over SSH, an S3 or B2 bucket, or a folder on another disk. restic encrypts everything on this computer before it
leaves, keeps the history as snapshots and sends only what changed.

Sync is not a backup: Hub, iCloud or Jottacloud carry a deletion or a broken file to every device. A backup keeps the
version from before, somewhere else.

Originals that [Photos Cloud](../plugins/photos/README.md#it-isnt-a-backup) has moved off this computer aren't in the backup
either: they need a second copy of their own.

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

- **A repository made before**: `setup REPO --existing` asks for its password. A new computer or a reinstall:
  [below](#a-new-computer).
- **The password from your password manager** instead of the keyring: `--password-cmd "op read op://Private/Backup/password"`.
- **Other folders than your home**: `--path /srv/data` (again for more), or `path =` lines in the settings.

A [Hetzner Storage Box](https://www.hetzner.com/storage/storage-box/) suits it: turn SSH on, make a sub-account for
backups only (so nothing that mounts your files can delete them), give it a host in `~/.ssh/config` (`Port 23`) and
add your key with `ssh-copy-id -s -i KEY.pub HOST`. A sub-account writes only under `/home`:
`sftp:backup-box:/home/laptop`. The timer backs up with no one at the screen, so its key can't ask for a passphrase or
an agent's approval (1Password's): give the host a key of its own without one (`IdentityFile`, `IdentitiesOnly yes`).

### S3, B2 and rclone

Setup asks for no keys: restic reads them from a file of its own kind, which the daily timer sees too. Keys only in
your shell's environment (`AWS_ACCESS_KEY_ID`, `B2_ACCOUNT_ID`) work by hand, but not in the timer.

- **S3**: the keys go in `~/.aws/credentials` (`chmod 600`), then `setup s3:https://s3.eu-central-1.amazonaws.com/BUCKET/laptop`:

  ```ini
  [default]
  aws_access_key_id = …
  aws_secret_access_key = …
  ```

- **B2**: by its S3 address (`s3:https://s3.REGION.backblazeb2.com/BUCKET/laptop`) and the same file, with an
  application key as the two keys. `b2:` addresses read theirs only from the environment.
- **Anything else rclone knows** (Google Drive, Dropbox, WebDAV): `sudo dnf install rclone`, `rclone config`, then
  `setup rclone:REMOTE:laptop`.

## Is it working?

**Settings › Backup** in the Launcher, and Backup & Hub in the [Settings window](settings.md), say when the last backup
was, where it goes and what to do if something is wrong. They read only this computer, so they open at once, away from
home too. From there:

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
they go. Everything at once is the next section.

Claude can do it too ([Access](claude.md#what-each-area-gives)): ask for the file's versions or "when did this change",
for yesterday's version back (one file, beside the present one; Undo trashes it), or for a backup now before an update
(always on the card). Only in the folders Claude can use.

## A new computer

The files, settings, keyring passwords and programs come back, in the time of an install and the download.
You need the repository's password and the server's, both from your password manager: the old computer's keyring and SSH
keys are inside the backup.

1. **Install Fedora and Nightdrive** ([Install](install.md)), with **the same user name and password** as on
   the old computer: links and settings have your home's path in them, and the old keyring opens with the old login
   password. Reboot and log in, but don't join the Hub or open your apps yet: the old ones' files are coming.
2. **Reach the repository** from a terminal. For a server over SSH, put its host in `~/.ssh/config` under the name it
   had, with a new key, which `ssh-copy-id` takes there with the server's password (`-s` for a Storage Box):

   ```sh
   sudo dnf install restic rsync
   ssh-keygen -t ed25519 -N "" -f ~/.ssh/new-computer
   nano ~/.ssh/config        # Host backup-box, HostName, User, Port, IdentityFile ~/.ssh/new-computer
   ssh-copy-id -s -i ~/.ssh/new-computer.pub backup-box
   ```

   S3 and rclone need their keys' file again ([above](#s3-b2-and-rclone)).
3. **Restore** beside your home. Take the id of the old computer's latest backup from the list:

   ```sh
   nightdrive backup setup sftp:backup-box:/home/laptop --existing --no-timer
   nightdrive backup snapshots
   nightdrive backup restore 1a2b3c4d ~/restored
   ```

4. **Your own additions to Nightdrive** ([the local slots](make-it-yours.md)), if you have any, are in the old
   `dotfiles`. List them, and copy what you want to `~/dotfiles`; leave `config/hypr/local.lua`, which is for the old
   computer's screen and keyboard:

   ```sh
   cd ~/restored$HOME/dotfiles
   git ls-files --others --exclude=__pycache__
   ```

5. **Move the files into place**, all but Nightdrive's own folder and what belongs to the old computer: its screens and
   mouse wheel, its backups' state and timer, and what its Hub sync last saw (without it the first sync only adds, and
   never deletes). It takes no more space, and reboots at once, so that no program writes its new settings over the old:

   ```sh
   cd ~/restored$HOME && s=/.local/state/nightdrive &&
   rsync -aHX --link-dest="$PWD" --exclude=/dotfiles --exclude=$s/{backup,hub,display,arrangement} \
     --exclude=$s/{virtual-displays,mouse-scroll} \
     --exclude=/.config/systemd/user/timers.target.wants/nightdrive-backup.timer ./ ~/ &&
   ~/dotfiles/link.sh && sudo reboot
   ```

   If it stops with an error, see to that (a full disk) and run it again before you reboot.

6. **Install the programs** you had and this computer doesn't. Look through `missing.txt` first: on a different kind
   of computer, take out kernels and drivers.

   ```sh
   cd ~/restored$HOME/.local/state/nightdrive/backup/programs
   comm -13 <(dnf repoquery --userinstalled --queryformat '%{name}\n' | sort) <(sort dnf.txt) > ~/missing.txt
   sudo dnf install --skip-unavailable $(cat ~/missing.txt)
   for app in $(cat flatpak.txt); do flatpak install --user -y flathub "$app"; done
   ```

   Both name what they can't find: it came from a repository of its own (RPM Fusion, a COPR), which you add first.
7. **Look around**, then remove the restored copy and turn the daily backup on (only the folders' rights are changed, as
   the files are the same ones as in your home):

   ```sh
   find ~/restored -type d -exec chmod u+w {} + && rm -rf ~/restored
   nightdrive backup timer on
   ```

**What doesn't come back**: `/etc` (Wi-Fi networks, printers, other dnf repositories, a plugin's part there: run
`nightdrive plugins install ID` again), and what the backup leaves out: caches, Steam's games, Garage's VMs, speech and
language models. Log in to Tailscale again. A note or task deleted after the backup may come back from it.

**The old computer's backups** stay in the repository, apart from the new one's. With another name for the new computer
nothing prunes them: `nightdrive backup restic forget --host OLD --keep-last 1 --prune` leaves only the last (not if
another computer in use has that name too: its backups would go as well). With the same name the weekly prune thins them as before. `restore` without an id takes this computer's own latest, so give the id
when you want the old one's.

**Was the old one stolen?** Its SSH keys came back with your home: make new ones, and take the old ones off the servers.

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
  disks and network mounts always. The file is written once, and your lines
  stay as they are: `nightdrive update` only adds a folder that belongs with one you leave out (`Steam-ARM64` with
  `Steam`), once, so take it out and it stays out.
- **The programs installed** are listed in the backup, as the programs themselves aren't in it: your dnf packages in
  `~/.local/state/nightdrive/backup/programs/dnf.txt` and the Flatpak apps in `flatpak.txt` beside it, a name a line,
  as `dnf install` and `flatpak install` take them. They go along with other folders than your home (`path =`) too.
  Web apps and plugins come back with the home folder. `/etc` isn't backed up.
- **What it keeps**: 7 daily, 8 weekly, 24 monthly and 10 yearly snapshots, pruned weekly (`keep-daily =` … in the
  settings). Each computer's own, and each set of paths apart, so computers sharing a repository (even of the same
  name) never prune each other's. Monthly, 5 % of the data is read back to check it.
- **The Hub's machine** backs up `~/nightdrive-hub-backup`, the Hub's own nightly copy, rather than its live data
  ([Hub](hub.md) › Backup and restore). A Hub's machine without Nightdrive has a way of its own, `install-server.sh
  --offsite`, there too.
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
there (a whole home: [A new computer](#a-new-computer)). The settings are `~/.config/nightdrive/backup.conf`, and they stay with this computer.
