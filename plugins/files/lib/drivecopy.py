"""A copy onto an rclone mount (a network drive), fsops._copy_in's there: nothing whose files may be uploading is renamed
(netdrive's rclonefs.py says what rclone does then, #6171). A folder has its own name at once and fills up file by file,
each written under a hidden name until it is whole; then every file is looked up. As the folder is there to see, another
may put or change something in it meanwhile: a stop or a failure takes away only what is still as the copy made it.
"""
import os, shutil, time

import fsops
import rclonefs
from fsops import Refused, Stopped, free_name

SAME_TIME = 2                # s: a drive keeps a file's time by the second, or by two


class _Copy:
    """One copy's: what it has made so far, newest last"""

    def __init__(self, prog, early):
        self.prog, self.early = prog, early
        self.folders, self.links, self.files = [], [], []       # files: (path, size, time)

    def file(self, src, folder, to):
        """src into folder under the path to() gives"""
        fo, part = fsops._part_file(folder, src.name)
        before = self.prog.done
        dst = fsops._copy_file(src, part, self.prog, fo, to, self.early)
        self.files.append((dst, self.prog.done - before, self.prog.seen[str(src)][2] / 1e9))
        return dst

    def tree(self, src, dst):
        """What is in the folder src into dst, which is there"""
        for child in sorted(src.iterdir()):
            to = dst / child.name
            if child.is_symlink():
                self.prog.saw(child)
                os.symlink(os.readlink(child), to)
                self.links.append(to)
            elif child.is_dir():
                os.mkdir(to)
                self.folders.append(to)
                self.tree(child, to)
            elif child.is_file():
                self.file(child, dst, lambda to=to: to)
            else:
                raise Refused(f"{child.name} isn't a file or a folder: it isn't copied.")
        shutil.copystat(src, dst)


def copy_in(src, into, prog, name, mount):
    """src (a file or a folder) into the folder into as name, or the first free one; its path. mount: rclonefs's"""
    # Ours renames an open file at once, in its cache. Another mount may have no cache, and rclone then renames the file
    # after it is closed, telling no one when that fails: there it is closed first
    made = _Copy(prog, early=mount[2].startswith(rclonefs.DEVICE))
    try:
        if not src.is_dir():
            with rclonefs.copying(into / name):    # the folder it goes into isn't renamed meanwhile
                dst = made.file(src, into, lambda: into / free_name(into, name, False))
                _arrived(made.files, into, name)
            return dst
        while True:
            dst = into / free_name(into, name, True)
            try:
                os.mkdir(dst)
                break
            except FileExistsError:            # taken this very moment
                continue
        made.folders.append(dst)
        with rclonefs.copying(dst):
            made.tree(src, dst)
            _arrived(made.files, into, name)
        return dst
    except BaseException:
        if made.folders and _gone(made.folders[0]):
            raise Refused(f"{name} was moved or renamed in {into.name} while it was copied: what was copied by then "
                          "is where it went.")
        left = _take_back(made)
        if left:
            raise Refused(f"{name} wasn't copied whole. {left} of what is in {into.name} by its name stayed there: "
                          "changed or added since, or it couldn't be removed.")
        raise


def _gone(path):
    """Whether path isn't there. A drive that went away (ENOTCONN, EIO) says nothing of that."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return True
    except OSError:
        pass
    return False


def _arrived(files, into, name):
    """Every file copied is there under its own name and size; Refused when not, so that nothing says done and a
    move's original stays"""
    missing = 0
    for path, size, _ in files:
        if fsops.stopping():
            raise Stopped()
        try:
            missing += os.lstat(path).st_size != size
        except FileNotFoundError:
            missing += 1
    if missing:
        raise Refused(f"{name}: {missing} of {len(files)} file{'' if len(files) == 1 else 's'} didn't arrive in {into.name}.")


def _take_back(made):
    """What the copy made, removed again, but not a file changed since, and only empty folders; how many stayed"""
    left = 0
    for path, size, when in made.files:
        try:
            st = os.lstat(path)
            if st.st_size != size or abs(st.st_mtime - when) > SAME_TIME:
                left += 1
            else:
                os.unlink(path)
        except FileNotFoundError:
            pass
        except OSError:
            left += 1
    for path in made.links:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        except OSError:
            left += 1
    for d in reversed(made.folders):
        for wait in (0.2, 1, 2, None):         # an upload just cancelled may have its .partial on the server a while
            try:
                os.rmdir(d)
            except FileNotFoundError:
                pass
            except OSError:
                if wait and not left:
                    time.sleep(wait)
                    continue
                left += 1
            break
    return left
