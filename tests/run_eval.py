"""Standalone entry point for the four-case evaluation."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from src.cli import main

    raise SystemExit(main(["eval", *sys.argv[1:]]))
