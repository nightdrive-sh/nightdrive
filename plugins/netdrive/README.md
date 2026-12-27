# Network Drives

A Storage Box, an SFTP server or any rclone remote as a folder in your home, the same in every app: Files, the Open dialogs, a terminal. Opened and saved files stay in a cache, so they open offline too, and what you save without a network is uploaded once it is back. Without a network no app hangs on the folder: a file that has to be fetched gives an error instead.

- Each drive is a folder under `~/Storage` (or where you say), mounted at login with rclone. It shows in Files' sidebar with the disks.
- An ssh drive logs in as ssh does, with its Host in `~/.ssh/config` and its key or agent (1Password's too), so no password is stored anywhere. Its `.ssh` folder is hidden, so its keys can't be deleted by accident.
- Every drive connects at login. With 1Password's agent each one asks 1Password to unlock, all at once: `netdrive key NAME|all` gives the drives a key of their own instead (below).
- Any other remote (S3, WebDAV, Jottacloud, Google Drive …) is first made with `rclone config`, which keeps what it needs to log in.
- `--read-only` mounts a drive that nothing can change through, e.g. a photo library.
- The top bar shows an icon only when a drive needs a look: orange while one waits for its host (offline) or another program disconnected it, red when one failed or its server refuses a saved file, and a count while files upload. Its menu lists the drives and has Connect again.
- Files connects a drive only when you open it, so with 1Password locked it asks to unlock then, not when Files opens. Nautilus and GTK apps' own Open dialogs start GNOME's disk monitor, which connects every drive at once.
- Claude can tell how the drives are, and mount, unmount or connect one again (Settings › Claude › Access › Netdrive): a notification with Undo, which puts it back as it was.

## Without a network

- **What works offline:** folders opened in the last minute, the files in the cache, free space and saving.
- **What gives an error:** a folder not opened in the last minute, or a new folder, after a few seconds. A file that isn't in the cache yet, after 25–40 seconds (rclone tries to fetch it several times).
- **Files saved offline** are uploaded within a few minutes once the network is back. They wait through a restart, `netdrive stop` and a change of key too, and `netdrive remove` refuses while there are any (`--force` throws them away).
- **Started without a network,** the computer mounts its drives once their hosts answer.

## In a terminal

    netdrive add Files --ssh storage-files                    # ~/Storage/Files, from a Host in ~/.ssh/config
    netdrive add Photos --ssh storage-photos --read-only      # ~/Storage/Photos, read only
    netdrive add Work --remote s3:bucket --path ~/Work        # any rclone remote, a folder of your choice
    netdrive list                                             # the drives and their state (--json)
    netdrive stop Photos                                      # unmount, and not at login (start mounts it again)
    netdrive restart all                                      # connect again now
    netdrive refresh Files                                    # show changes made elsewhere now, not in a minute
    netdrive remove Photos                                    # forget it and its cache; the files on the server stay
    netdrive key all                                          # log in with the drives' own key, not 1Password (--off: back)

A Hetzner Storage Box's sub-account as an ssh Host (port 23, then `ssh-copy-id -p 23 -s storage-files` once for the key):

    Host storage-files
        HostName u123456-sub1.your-storagebox.de
        User u123456-sub1
        Port 23

### The drives' own key

- **What `netdrive key` does:** it makes `~/.ssh/netdrive` once, with a random passphrase kept in the login keyring (no one types or sees it). It adds the public key to each drive's host with `ssh-copy-id` (logging in as before, so 1Password asks once per host) and connects the drive again with it.
- **At login** the drives' own ssh agent unlocks the key from the keyring without a prompt, once your password at the login screen has opened the keyring. Until then the drive waits and says so in the menu.
- **What stays:** `~/.ssh/config` doesn't change, and the Host's own key still logs in everywhere else.
- **The trade:** while you're logged in, a program running as you can use that key, where 1Password asks for each app. So give it an account that reaches only the drive, such as a Storage Box sub-account (only its own folder), set read-only in Hetzner's console for a read-only drive, and turn on the Storage Box's snapshots.
- **To take the key back,** delete its line (`nightdrive-netdrive`) from the account's `.ssh/authorized_keys` (`sftp -P 23 HOST`), then `netdrive key NAME --off`.

### Inside

Each drive is a user service, `nightdrive-netdrive@NAME.service`: `journalctl --user -u nightdrive-netdrive@Files` shows its log. The list is in `~/.config/nightdrive/netdrive.json`, the cache in `~/.cache/netdrive` (at most 20 GB a drive, a file kept 7 days after its last use). Drives aren't in `nightdrive backup`: it stays on the computer's own disk.

A drive sends `netdrive.mounted` (`name`, `path`) when it is mounted and `netdrive.failed` (`name`, `reason`) when it fails, once until it mounts again, on the signal bus ([docs/signals.md](../../docs/signals.md)).

## Troubleshooting

- **Disconnected by another program:** Eject in Nautilus or another program disconnected the drive, and it stays so until Connect again or the next login.
- **Don't rename or move a folder whose files are still uploading** in a terminal or another program: rclone leaves some of them on the server under the old name. Files waits for the uploads, or says to try later.
- **A drive doesn't mount, as its folder isn't empty:** while a drive isn't mounted, its folder is an empty local folder. Something saved there keeps the drive from mounting, and the menu says so, rather than vanishing under the drive: move it away and Connect again.

Homepage: https://rclone.org
Needs: rclone and fuse3 (installed with it), and a server or an rclone remote
