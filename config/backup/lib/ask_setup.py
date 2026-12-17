"""`nightdrive backup setup` without a repository: the questions (Settings › Backup › Set up backup… opens it in a
terminal, #1615). It only fills in the arguments; cli.cmd_setup does the rest as for one typed whole."""
import os
import shutil
import subprocess
import sys

INTRO = """Back up this computer once a day with restic, encrypted, to a place of your own.

Where to? For example
  sftp:backup-box:/home/laptop    a server over SSH (a host in ~/.ssh/config)
  /run/media/you/Disk/backup      a folder on another disk
Other places, such as S3 and B2: nightdrive.sh › Documentation › Backup.
"""


def yes(question, default):
    answer = input("%s [%s] " % (question, "Y/n" if default else "y/N")).strip().lower()
    return default if not answer else answer.startswith("y")


def place(text):
    """What was typed as a repository, or None when it can't be one: a bare word would be a folder wherever the
    terminal happened to open."""
    text = text.strip()
    if text.startswith("~"):
        text = os.path.expanduser(text)
    return text if text.startswith("/") or ":" in text.strip(":") else None


def fill(a, configured):
    """a.repository and a.existing asked of the person. False when there is no one to ask, or they gave up."""
    if configured:
        print("Backup is set up already, to %s. To change the place: nightdrive backup setup REPOSITORY --force"
              % configured["repository"])
        return False
    if not sys.stdin.isatty():
        print("nightdrive backup setup REPOSITORY (docs/backup.md)", file=sys.stderr)
        return False
    try:
        if not shutil.which("restic"):
            if not yes("restic, which makes the backups, isn't installed. Install it now (sudo dnf install restic)?", True):
                return False
            if subprocess.run(["sudo", "dnf", "install", "-y", "restic"]).returncode:
                return False
            print()
        print(INTRO)
        while not a.repository:
            a.repository = place(input("Repository: "))
            if not a.repository:
                print("A whole path (/…) or a place with its kind (sftp:HOST:/folder). Ctrl+C gives up.")
        a.existing = a.existing or yes("Is there a restic backup in it already, which you have the password of?", False)
    except (EOFError, KeyboardInterrupt):
        print("\nNothing was set up.")
        return False
    return True
