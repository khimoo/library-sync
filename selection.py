"""Optional Git-aware selection shared by exchange and backup."""
import os
from pathlib import Path
import subprocess

from storage import regular

GENERATED = {"target", "node_modules", "dist", "build", "__pycache__", "venv", "result"}


def enabled():
    return bool(os.environ.get("LIBRARY_GIT_EXTENSIONS"))


def selected(root, keys):
    if not enabled():
        return set(keys)
    extensions = set(os.environ["LIBRARY_GIT_EXTENSIONS"].lower().split())
    if not (root / ".gitignore").is_file() or (root / ".gitignore").is_symlink():
        raise ValueError("同期対象の .gitignore がありません")
    candidates = []
    for key in keys:
        path = Path(key)
        if (path.is_absolute() or str(path) != key or path.suffix.lower() not in extensions
                or any(p.startswith(".") or p in GENERATED for p in path.parts)):
            continue
        if any(os.path.lexists((root / parent) / ".git") for parent in path.parents if parent != Path(".")):
            continue
        candidates.append(os.fsencode(key) + b"\0")
    if not candidates:
        return set()
    # check-ignore omits tracked files, including those added with git add -f.
    run = subprocess.run(["git", "check-ignore", "-v", "--stdin", "-z"], cwd=root,
                         input=b"".join(candidates), stdout=subprocess.PIPE)
    if run.returncode not in (0, 1):
        raise ValueError("Git の除外設定を確認できません")
    repo = Path(os.fsdecode(subprocess.check_output(
        ["git", "rev-parse", "--show-toplevel"], cwd=root).rstrip(b"\n")))
    # A more specific ignore rule (e.g. private.csv) means local only.
    fields = run.stdout.split(b"\0")[:-1]
    return {os.fsdecode(path) for source, _, pattern, path in zip(*[iter(fields)] * 4, strict=True)
            if pattern == b"*" and (root / ".gitignore").samefile(repo / os.fsdecode(source))}


def files(directory):
    def fail(error):
        raise error
    for folder, dirs, names in directory.walk(on_error=fail):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (folder / d).is_symlink()
                   and not (enabled() and (d in GENERATED or os.path.lexists(folder / d / ".git")))]
        for name in names:
            path = folder / name
            if not name.startswith(".") and regular(path):
                yield str(path.relative_to(directory))
