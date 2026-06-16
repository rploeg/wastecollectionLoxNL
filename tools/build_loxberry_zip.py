#!/usr/bin/env python3
"""Build a LoxBerry-compatible plugin ZIP archive."""

from __future__ import annotations

import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT = REPO_ROOT / "wastecollectionloxnl.zip"
PLUGIN_DIR = "wastecollectionloxnl"

EXCLUDE_DIRS = {".venv", "_pkg", "tests", "tools", "__pycache__", ".git"}
EXCLUDE_FILES = {"wastecollectionloxnl.zip", "README.md", ".gitignore", ".gitattributes", "release.cfg"}


def should_include(path: Path) -> bool:
    parts = set(path.parts)
    if parts & EXCLUDE_DIRS:
        return False
    return path.name not in EXCLUDE_FILES


def main() -> None:
    if OUTPUT.exists():
        OUTPUT.unlink()

    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(REPO_ROOT.rglob("*")):
            if not path.is_file() or not should_include(path):
                continue

            rel = path.relative_to(REPO_ROOT)
            archive_name = f"{PLUGIN_DIR}/{rel.as_posix()}"
            zf.write(path, archive_name)

    print(f"Created {OUTPUT} ({OUTPUT.stat().st_size} bytes)")
    with zipfile.ZipFile(OUTPUT, "r") as zf:
        names = zf.namelist()
        print("Sample entries:")
        for name in names[:10]:
            print("  ", name)
        bad = [name for name in names if "\\" in name]
        print("Backslashes found:", bool(bad), "count=", len(bad))


if __name__ == "__main__":
    main()
