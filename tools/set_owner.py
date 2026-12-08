#!/usr/bin/env python3
"""Puts your GitHub name into the clone address in README.md.

usage: python tools/set_owner.py YOUR-GITHUB-NAME

README.md holds the placeholder OWNER in one place (the git clone line). The GitHub name may differ from the
nickname used on the contest page, so it is not guessed. Run this once, after the repository exists.
"""
import os
import re
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TOKEN = "github.com/OWNER/"


def apply(text: str, owner: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", owner or ""):
        raise ValueError("a GitHub name has letters, digits and hyphens only (up to 39 characters)")
    if text.count(TOKEN) != 1:
        raise ValueError("README.md must hold %s exactly once (found %d). Was the name set already?" % (TOKEN, text.count(TOKEN)))
    return text.replace(TOKEN, "github.com/%s/" % owner)


def main(argv) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    path = os.path.join(ROOT, "README.md")
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    try:
        new = apply(text, argv[1])
    except ValueError as e:
        print("not changed: " + str(e))
        return 1
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    print("README.md now clones https://github.com/%s/holiday-rush-desk" % argv[1])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
