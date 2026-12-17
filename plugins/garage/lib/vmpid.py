"""The pid of a VM's qemu for Garage's Python helpers (bootwait.py, vmwatch.py), by lib/vmpid.sh's vm_pid: whether a pid
file's process is that VM's qemu is decided there only."""
import os
import subprocess

SH = os.path.join(os.path.dirname(os.path.realpath(__file__)), "vmpid.sh")


def vm_pid(vmdir):
    """0 when the VM isn't running."""
    r = subprocess.run(["bash", "-c", '. "$1"; vm_pid "$2"', "vmpid", SH, vmdir],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return int(r.stdout) if r.returncode == 0 else 0
