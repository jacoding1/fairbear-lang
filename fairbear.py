#!/usr/bin/env python3
"""Run Fairbear without installing it:  python fairbear.py run hello.farrin"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fairbear.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
