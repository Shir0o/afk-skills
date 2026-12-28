#!/usr/bin/env python3
"""Generate or verify SHA256SUMS for the installable AFK skill files.

SHA256SUMS lists install-destination paths (.agents/skills/...), so after
running the README install snippet from the repo root:

    curl -fsSL "$AFK_BASE/SHA256SUMS" -o .agents/skills/afk-skills.SHA256SUMS
    sha256sum -c .agents/skills/afk-skills.SHA256SUMS

every downloaded file is verified in place. The release workflow runs this
script with --check on each version tag to reject a drifted manifest.
"""

import argparse
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "SHA256SUMS"


def distributable_files():
    files = list(ROOT.glob("skills/*/SKILL.md"))
    for script in ROOT.glob("skills/*/scripts/*.py"):
        if not script.name.startswith("test_"):
            files.append(script)
    return sorted(files, key=lambda path: path.as_posix())


def render():
    lines = []
    for path in distributable_files():
        rel = path.relative_to(ROOT).as_posix()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  .agents/{rel}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit non-zero if SHA256SUMS does not match the checked-in files",
    )
    args = parser.parse_args()

    expected = render()
    if args.check:
        actual = MANIFEST.read_text() if MANIFEST.is_file() else ""
        if actual != expected:
            print(
                "SHA256SUMS is out of date; run scripts/update_sha256sums.py",
                file=sys.stderr,
            )
            return 1
        return 0

    MANIFEST.write_text(expected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
