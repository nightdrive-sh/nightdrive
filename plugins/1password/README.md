# 1Password

Your passwords without opening the 1Password window: the app and its `op` command line tool, set up for Nightdrive.

- Launcher › Passwords: search, and Enter copies the password, Shift+Enter the username and Ctrl+Enter the one-time code. A copied password leaves the clipboard after 45 seconds.
- Hyper P brings up 1Password, hidden from screen sharing.
- The SSH agent keeps your SSH keys in 1Password, for Git and ssh.

## Setting up

The installer gets the app from 1Password's own download (its signature checked) and the CLI from 1Password's repository. Then, in 1Password › Settings › Developer, turn on Integrate with 1Password CLI, which the Passwords level needs, and the SSH agent if you like. For Firefox, add the 1Password extension. In Brave or Chromium, your [web apps](../../docs/desktop.md#web-apps) get it too.

## Updating

The CLI comes with the system's updates. The app has no updater of its own: quit it (its tray icon › Quit) and run `~/dotfiles/plugins/1password/install.sh --update`, which installs 1Password's latest download, signature checked, when it has changed.

## Troubleshooting

- **1Password's own shortcuts** (Settings › General: Quick Access, Autofill…) don't reach it on Hyprland: the app catches them the X11 way, which a Wayland desktop doesn't pass on. Hyper P brings up the app instead.

Homepage: https://1password.com
Needs: a 1Password account
Keys: Hyper P
