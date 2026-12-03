#!/usr/bin/env python3
"""Sends garage.vm.stopped when a VM's qemu goes, whatever ended it: Shut down, Force off, a shutdown inside the guest,
a crash. lib/qemu.sh's start runs it in the background, once per start:

    vmwatch.py VMDIR

It waits on the process itself (a pidfd, which becomes readable when the process ends): no polling, and qemu needn't
be its child (start runs it with setsid -f, in a scope of its own: garage-ctl's detach). qemu's pid is in VMDIR/pid (-pidfile). If qemu has gone already, or the
pidfd can't be had (an old kernel), the signal goes at once rather than never, as the VM isn't running then either.
"""
import os
import select
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))   # -I leaves the script's folder out
import sigemit  # noqa: E402


def qemu_pid(vmdir):
    try:
        with open(os.path.join(vmdir, "pid")) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return 0


def wait_gone(pid):
    """Returns once the process has ended (at once if it has already)."""
    if pid <= 0:
        return
    try:
        fd = os.pidfd_open(pid)
    except (OSError, AttributeError):
        return
    try:
        select.select([fd], [], [])
    finally:
        os.close(fd)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    vmdir = sys.argv[1]
    wait_gone(qemu_pid(vmdir))
    sigemit.emit("garage.vm.stopped", {"name": sigemit.vm_name(vmdir)})


if __name__ == "__main__":
    main()
