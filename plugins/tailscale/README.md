# Tailscale

A private network between your own devices: reach your home server, NAS or Home Assistant from anywhere, as if you were at home.

![Tailscale's menu in the top bar](tailscale.jpg)

- **In the top bar:** the icon shows whether you're connected, and a right click turns Tailscale on or off.
- **Your devices** in its menu, each address one click away.
- **Screens**, at the top of the menu: a click shows another Nightdrive computer's screen in a window here.
- **Terminal** opens `ssh` to a computer of yours.
- **Wake** starts a computer that is off, over the network.
- **Claude** can tell whether Tailscale is on and which of your devices are online, with their addresses (Settings › Claude › Access › Tailscale).

## Setting up

Log in once after installing: Welcome to Nightdrive (Launcher › System › *Set up Nightdrive*) walks you through it, with Claude or without. Or pick *Log in* in the top bar menu. The installer makes you Tailscale's operator, so no password is needed.

## Details

- **The menu** lists your devices. A click on one opens it, with buttons under it: *Terminal* on a computer that is on opens a terminal with `ssh` to it (by its Tailscale name, with your own user name or the `User` in `~/.ssh/config`), and *Wake* on one that is off starts it. Another click closes it, Esc too. The copy button at each row's right edge copies the device's address; phones and other people's devices have only that. Offline devices wait behind a closed row (*6 offline devices*); on a shared tailnet, other people's devices wait under their owner's name. Launcher › Settings › Tailscale lists them too, by the same names: the ones in Tailscale's admin console.
- **Screens** lists the computers whose screen you can open here ([`nightdrive connect`](../../docs/commands.md#network-and-printers)): your Nightdrive computers that are on, those in [`nightdrive sync`](../../docs/sync.md) and any you have reached once with `nightdrive connect NAME` (a server has no desktop to show, and a Mac's Screen Sharing isn't supported). The Launcher has the same as *Connect to NAME*. A click opens it. A computer has one window: while it is open, a click brings it forward, and its ✕ (the Launcher's *Close NAME's screen*) ends it, as ⌘W over the window goes to that computer. A notification says it is connecting, and why when it can't; while a screen is open, your top bar has a screen icon too (the arrow coming in), whose menu lists the open ones under *Viewing*: a click brings one forward, ✕ closes it. The other computer's top bar shows it in orange while you look, and its menu tells who looks and stops it.
- **Wake** starts an offline computer over the network (Wake-on-LAN), and a notification tells when it answers. It is there once the computer has been learned, while it was on, with `nightdrive wake learn NAME`, NAME being its Tailscale name ([Commands](../../docs/commands.md#network-and-printers)), and only where it can work: on its network, or anywhere through a helper (`--via HOST`).

## Troubleshooting

- **The switch says *Permission denied*:** make yourself Tailscale's operator once, `sudo tailscale set --operator=$USER`.

Homepage: https://tailscale.com
Needs: a Tailscale account (free for personal use)
