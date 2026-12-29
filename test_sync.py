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

    def test_git_selection(self):
        from unittest.mock import patch
        for root in (self.a, self.b):
            subprocess.run(["git", "init", "-q", root.parent], check=True)
            (root / ".gitignore").write_text("*\n!*/\n!*.md\n!public.csv\nprivate.csv\n")
        for name in ("図.png", "tracked.png", "private.csv", "public.csv", "data.csv", ".env", "note.md",
                     "target/generated.png", "nested/図.png", "inner/private.png"):
            file = self.a / name
            file.parent.mkdir(exist_ok=True)
            file.write_text(name)
        subprocess.run(["git", "init", "-q", self.a / "inner"], check=True)
        subprocess.run(["git", "add", "-f", "tracked.png"], cwd=self.a, check=True)
        with patch.dict(os.environ, LIBRARY_GIT_EXTENSIONS=".png .csv"):
            self.assertIn("0件", self.cli(self.b, "backup"))
            self.cli(self.a)
            self.cli(self.b)
            self.cli(self.a, "backup")
            self.cli(self.a, "restore", "--target", self.root / "restore")
            self.cli(self.a, "recover", "--target", self.root / "recover")
            for folder in (self.b, self.root / "restore", self.root / "recover" / self.a.name):
                self.assertEqual({str(p.relative_to(folder)) for p in folder.rglob("*")
                                  if p.is_file() and p.name != ".gitignore"},
                                 {"図.png", "data.csv", "nested/図.png"})
            subprocess.run(["git", "add", "-f", "図.png"], cwd=self.b, check=True)
            (self.b / "図.png").write_text("Git")
            (self.a / "図.png").write_text("remote")
            self.cli(self.a)
            self.cli(self.b)
            self.assertEqual((self.b / "図.png").read_text(), "Git")
            (self.b / ".gitignore").unlink()
            self.cli(self.b, fail=True)

    def test_git_ownership_changes(self):
        from unittest.mock import patch

        def git(root, *args):
            subprocess.run(["git", *args], cwd=root, check=True, stdout=subprocess.DEVNULL)

        def write(root, text, *names):
            for name in names:
                (root / f"{name}.png").write_text(text)

        def read(root):
            return {p.stem: p.read_text() for p in root.glob("*.png")}

        for root in (self.a, self.b):
            git(root, "init", "-q", root.parent)
            (root / ".gitignore").write_text("*\n")
        names = ("edited", "both", "removed", "handed", "local")
        with patch.dict(os.environ, LIBRARY_GIT_EXTENSIONS=".png"):
            for text in ("v1", "v2"):
                write(self.b, text, *names)
                self.cli(self.b)
            self.cli(self.a)

            git(self.b, "add", "-f", *(f"{n}.png" for n in names if n != "local"))
            git(self.a, "add", "-f", "handed.png")
            (self.b / ".gitignore").write_text("*\nlocal.png\n")
            write(self.b, "b", "edited", "both", "local")
            write(self.a, "a", "both", "handed", "local")
            self.cli(self.b)
            self.cli(self.a)
            self.cli(self.b)
            outside = dict(edited="b", both="b", removed="v2", handed="v2", local="b")
            self.assertEqual(read(self.b), outside)

            git(self.a, "rm", "-qf", "--cached", "handed.png")
            git(self.b, "rm", "-qf", "--cached", "edited.png", "both.png")
            git(self.b, "rm", "-qf", "removed.png", "handed.png")
            (self.b / ".gitignore").write_text("*\n")
            self.cli(self.a)
            held = self.cli(self.b, fail=True)
            self.assertEqual({n for n in names if n in held}, {"both", "removed", "local"})
            self.assertEqual(read(self.b), dict(edited="b", both="b", handed="a", local="b"))
            held = self.cli(self.a, fail=True)
            self.assertEqual({n for n in names if n in held}, {"both", "local"})
            self.assertEqual(read(self.a), dict(edited="b", both="a", removed="v2", handed="a", local="a"))
