"""Loads a program and every file it `use`s.

    use "shapes.farrin"      # or just  use "shapes"

A used file is a toolbox: it may contain functions, structures, enums, tests and
its own `use` lines, but no loose instructions (those belong to the program
that uses it). Paths are relative to the file that says `use`. Every file is
loaded once, even if several files use it (or they use each other).
"""

from __future__ import annotations

import os
from typing import Dict, List, Tuple

from . import nodes as N
from .diagnostics import FairbearError, did_you_mean
from .parser import parse

MAX_FILES = 2000


class Loader:
    def __init__(self):
        self.files: List[Tuple[str, str]] = []   # (display name, source) by file number
        self.paths: List[str] = []
        self.seen: Dict[str, int] = {}
        self.root = "."

    @property
    def names(self) -> List[str]:
        return [n for n, _ in self.files]

    def read(self, path: str) -> str:
        with open(path, "rb") as fh:
            data = fh.read()
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return data.decode("latin-1")

    def display(self, path: str) -> str:
        rel = os.path.relpath(path, self.root)
        return path if rel.startswith("..") and os.path.isabs(path) else rel.replace(os.sep, "/")

    def load(self, path: str, source: str = None) -> N.Program:
        """Load the main program file; raises FairbearError(s) on problems.
        `source` overrides the file's contents (an editor's unsaved text)."""
        self.root = os.path.dirname(os.path.abspath(path))
        self.files.append((path, self.read(path) if source is None else source))
        self.paths.append(os.path.abspath(path))
        self.seen[os.path.normcase(os.path.realpath(path))] = 0
        main = parse(self.files[0][1], 0)
        funcs, structs, enums = list(main.functions), list(main.structs), list(main.enums)
        queue = [(0, main)]
        while queue:
            idx, prog = queue.pop(0)
            for u in prog.uses:
                target = self.resolve(idx, u)
                key = os.path.normcase(os.path.realpath(target))
                if key in self.seen:
                    continue
                if len(self.files) >= MAX_FILES:
                    raise FairbearError("FB301", "Too many files are being used.", u.line, u.col, 3)
                new_idx = len(self.files)
                self.seen[key] = new_idx
                self.files.append((self.display(target), self.read(target)))
                self.paths.append(target)
                sub = parse(self.files[new_idx][1], new_idx)
                if sub.main:
                    s = sub.main[0]
                    raise FairbearError(
                        "FB302", "A file that is used by another file can only contain functions, "
                        "structures and enums.", s.line, s.col, 1,
                        "Move this instruction into the main program, or put it inside a function.")
                main.tests.extend(sub.tests)
                funcs += sub.functions
                structs += sub.structs
                enums += sub.enums
                queue.append((new_idx, sub))
        main.functions, main.structs, main.enums = funcs, structs, enums
        main.file_names = self.names
        return main

    def resolve(self, idx: int, u: N.Use) -> str:
        base = os.path.dirname(self.paths[idx])
        name = u.path.replace("\\", "/")
        candidates = [name] if name.endswith(".farrin") else [name + ".farrin", name]
        for c in candidates:
            full = os.path.normpath(os.path.join(base, c))
            if os.path.isfile(full):
                return full
        folder, wanted = os.path.split(candidates[0])
        here = []
        try:
            here = [f for f in os.listdir(os.path.join(base, folder)) if f.endswith(".farrin")]
        except OSError:
            pass
        guess = did_you_mean(wanted, here)
        if guess and not name.endswith(".farrin"):
            guess = guess[:-len(".farrin")]
        shown = f"{folder}/{guess}" if folder and guess else guess
        hint = f"Did you mean \"{shown}\"?" if guess else \
            "The file name is looked up next to the file that says `use`."
        raise FairbearError("FB300", f"I can't find the file \"{u.path}\".", u.line, u.col,
                            len(u.path) + 6, hint)
