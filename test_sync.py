import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import pymupdf

from sharing import apply, combine


class TwoPCs(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.a = self.root / "a" / "Library"
        self.b = self.root / "b" / "別の場所"
        for folder in (self.a, self.b):
            folder.mkdir(parents=True)
        self.cli(self.a, "backup-init")

    def cli(self, root, *args, fail=False):
        env = dict(os.environ, LIBRARY_NODE=root.parent.name, LIBRARY_ROOT=str(root),
                   LIBRARY_REPOSITORY=str(self.root / "repo"),
                   LIBRARY_PASSWORD_FILE=str(self.root / "pass"),
                   XDG_CACHE_HOME=str(self.root / "cache"))
        p = subprocess.run([sys.executable, "-B", Path(__file__).with_name("cli.py"),
                            *(args or ("sync",))], env=env, capture_output=True, text=True)
        self.assertEqual(bool(p.returncode), fail, p.stderr)
        return p.stderr if fail else p.stdout

    def test_roundtrip(self):
        with pymupdf.open() as doc:
            doc.new_page()
            doc.save(self.a / "本.pdf")
        (self.a / "訳文").mkdir()
        note = Path("訳文/本.md")
        (self.a / note).write_text("初版")
        (self.a / ".hidden").write_text("private")
        (self.a / "link").symlink_to(self.a / note)
        self.cli(self.a)
        self.cli(self.b)
        self.assertEqual((self.b / "本.pdf").read_bytes(), (self.a / "本.pdf").read_bytes())
        self.assertEqual({p.name for p in self.b.iterdir()}, {"本.pdf", "訳文"})
        (self.b / note).write_text("追加")
        self.cli(self.b)
        self.cli(self.a)
        self.assertEqual((self.a / note).read_text(), "追加")
        self.cli(self.a, "backup")
        self.cli(self.a, "backup-check")
        self.cli(self.a, "restore", "--target", self.root / "restore")
        self.assertEqual((self.root / "restore" / note).read_text(), "追加")
        self.cli(self.b, "recover", "--target", self.root / "recovered")
        self.assertEqual((self.root / "recovered" / self.b.name / note).read_text(), "追加")
        (self.a / note).unlink()
        self.cli(self.a)
        self.assertIn(str(note), self.cli(self.b, fail=True))
        self.assertEqual((self.b / note).read_text(), "追加")

    def test_conflict_and_unsafe_path(self):
        a = {"x": ["one", {"a": 1}]}
        b = {"x": ["two", {"b": 1}]}
        self.assertEqual(combine(a, b), (a, ["x"]))
        with self.assertRaises(ValueError):
            apply(self.a, self.root, {}, {"../escape": ["a"*64, {}]})
