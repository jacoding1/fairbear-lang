#!/usr/bin/env python3
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_OUT = ROOT / "build" / "old-output"

# Safety: files we should never move
NEVER_MOVE = {
    "runtime.c",
    "runtime.h",
}

def ensure_dir(p: Path):
    p.parent.mkdir(parents=True, exist_ok=True)

def move_file(src: Path):
    rel = src.relative_to(ROOT)
    dest = BUILD_OUT / rel
    ensure_dir(dest)
    try:
        shutil.move(str(src), str(dest))
        print(f"Moved {rel} -> {dest.relative_to(ROOT)}")
    except Exception as e:
        print(f"Failed to move {rel}: {e}")

def collect_farrin_basenames():
    basenames = set()
    for d in [ROOT, ROOT / "examples", ROOT / "tests", ROOT / "tests" / "neg"]:
        if not d.exists():
            continue
        for p in d.rglob("*.farrin"):
            basenames.add(p.stem)
    return basenames

def should_move_c_file(p: Path, farrin_basenames: set) -> bool:
    name = p.name
    if name in NEVER_MOVE:
        return False
    # If there's a .farrin anywhere that matches this basename, treat as generated C
    if p.stem in farrin_basenames:
        return True
    # Otherwise, only move C files in examples/ or tests/ that have sibling .farrin
    if "examples" in p.parts or "tests" in p.parts:
        sibling_farrin = p.with_suffix(".farrin")
        if sibling_farrin.exists():
            return True
    return False

def main():
    farrin_basenames = collect_farrin_basenames()

    # Move root-level and subdirectory .exe files (generated binaries)
    for p in [ROOT, ROOT / "examples", ROOT / "tests"]:
        if not p.exists():
            continue
        for exe in p.rglob("*.exe"):
            move_file(exe)

    # Move generated .c files that correspond to .farrin programs
    for p in [ROOT, ROOT / "examples", ROOT / "tests"]:
        if not p.exists():
            continue
        for cfile in p.rglob("*.c"):
            if should_move_c_file(cfile, farrin_basenames):
                move_file(cfile)

    print("Cleanup completed.")

if __name__ == "__main__":
    main()
