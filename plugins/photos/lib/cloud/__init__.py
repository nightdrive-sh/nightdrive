"""Photos Cloud (#5855): the library's full copy in an rclone remote the user picks (a Storage Box, S3, Drive …), in the same
folders as on this machine. Losing a photo is the one thing it may never do, so:

- What a copy or a move did is known by reading the photo back from the remote (remote.look), never by rclone's word.
- Nothing in the cloud is written over or deleted. What has gone or changed here goes to the cloud's trash folder and stays
  30 days there (run.Run.purge); a file there that Photos didn't put isn't touched at all.
- What is about to be done is on record before it (state.py), so a run cut short anywhere is settled by the next.
- What can't be read never means "all deleted": the record missing or broken, the remote not answering or another folder
  than before, the library's disk away: each stops the run (Stop).
- One machine writes. Another one, or an old record brought back from a backup, is told by the cloud's own folder
  (remote.CONTROL). Another one may look at it (browse.py), and then nothing that changes it is even asked of rclone.

conf.py which remote; remote.py rclone; state.py the record; local.py the library's files; plan.py what is to be done, without
doing it; run.py doing it; check.py verify, status and rebuild; free.py, aside.py, fetch.py, keep.py, away.py and moved.py originals
that are only in the cloud; auto.py uploads by themselves, tell.py their signals, units.py their timer, progress.py how far one is, ended.py how one ended that couldn't record it;
places.py the remotes to choose from; catalog.py the list of the photos there, share.py that and the small pictures sent, pictures.py those
brought back, browse.py a computer that only looks; cmds.py, place_cmds.py and browse_cmds.py `photos cloud`."""
import library


class Stop(library.LibraryError):
    """Nothing more is done now. kind: setup, state, library, unreachable, elsewhere, writer, full, busy, failed"""

    def __init__(self, kind, text, host=None):
        """host: the computer that writes the cloud, for writer"""
        super().__init__(text)
        self.kind, self.host = kind, host
