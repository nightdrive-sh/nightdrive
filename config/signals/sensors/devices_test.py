"""devices.py: no local of run() is bound twice (#4682).

run()'s handlers are closures over its locals, which are read when a handler runs, not when it is made: a name
bound again further down (disks = dev_links.Storage, later disks = dev_disk.Disks) gave UDisks2's handlers the
second object, and storage.mounted never went. run() needs D-Bus and GLib's loop, so this reads its source.
"""
import ast, os, unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def reused(source):
    """Names bound by more than one statement directly in run()'s body that a nested function reads: the branches of
    one try count once (battery = … or None), a loop's own variable not at all unless a closure reads it."""
    run = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "run")
    counts, captured = {}, set()

    def stores(node):
        out = set()
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                out.add(n.id)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                out |= {(a.asname or a.name).split(".")[0] for a in n.names}
            elif isinstance(n, ast.arg):
                out.add(n.arg)
        return out

    for st in run.body:
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names = {st.name}
        else:
            names = stores(st)
        for fn in (n for n in ast.walk(st) if isinstance(n, (ast.FunctionDef, ast.Lambda)) and n is not run):
            reads = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
            captured |= reads - stores(fn)
        for name in names:
            counts[name] = counts.get(name, 0) + 1
    return {n for n, c in counts.items() if c > 1} & captured


class DevicesTest(unittest.TestCase):
    def test_no_local_bound_twice(self):
        with open(os.path.join(HERE, "devices.py")) as f:
            self.assertEqual(reused(f.read()), set())

    def test_catches_the_old_bug(self):
        src = "def run():\n    disks = 1\n    def fs():\n        disks.x\n    disks = 2\n"
        self.assertEqual(reused(src), {"disks"})
        try_branches = "def run():\n    try:\n        b = 1\n    except E:\n        b = None\n    f = lambda: b\n"
        self.assertEqual(reused(try_branches), set())


if __name__ == "__main__":
    unittest.main()
