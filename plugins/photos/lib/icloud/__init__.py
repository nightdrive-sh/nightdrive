"""New photos from iCloud Photos to this computer (#6162), without a Mac: a photo taken on the phone comes by itself to
~/Pictures/iCloud/YEAR/MONTH, where Photos shows it and Photos Cloud sends it on. The user's own library and the Shared Library;
not shared albums, hidden photos or deleted ones. Its rules:

- iCloud is only read. There is no code here that deletes or changes anything there, and what is deleted there stays here.
- What has been fetched once isn't fetched again (ledger.py), though it has since been moved, deleted or left only in the cloud here.
- Nothing here is written over, and a photo has its place only once it is whole (fetch.py): until then it is in a hidden folder.
- A fetch never signs in: it has no password to give. When Apple no longer takes the session, the user is told once (tell.py).
- The password is saved nowhere. The session, which opens the account's iCloud data, is in a folder of the user's alone that no
  backup takes (session.py).

apple.py is the one that talks to Apple, by icloudpd's library and in an environment of its own that install.py makes; remote.py is
this side of it. fetch.py goes through what iCloud has, here.py knows what is on this computer already, names.py where a photo goes.
conf.py the settings, auto.py fetching by itself and how that has gone, units.py its timer, cmds.py `photos icloud`."""
from cloud import Stop      # its kinds here: setup, writer, install, signin, password, refused, network, apple, denied, full,
                            # library, state, busy, held, part (one photo's own trouble), failed

__all__ = ["Stop"]
