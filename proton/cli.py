"""The ``proton`` command line tool."""

import argparse
import os
import re
import sys
from typing import List, Optional

from . import __version__

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "default")
TEMPLATE_FILES = ("main.py", "index.html", "README.md")
# Letters, digits, "_", "-" and "."; it cannot start with "." or "-", nor end with ".".
_NAME_RE = re.compile(r"\w(?:[\w.-]*[\w-])?")


def create_project(name: str, parent: str = ".") -> str:
    """Create the folder ``parent/name`` from the default template and return its path.

    Raises ``ValueError`` for an invalid name and ``FileExistsError`` when the
    target is a file or a folder that is not empty.
    """
    if not _NAME_RE.fullmatch(name):
        raise ValueError(
            "invalid project name %r: use letters, digits, '_', '-' or '.', without path separators" % name
        )
    target = os.path.abspath(os.path.join(parent, name))
    if os.path.exists(target) and (not os.path.isdir(target) or os.listdir(target)):
        raise FileExistsError("%s already exists and is not an empty folder" % target)
    os.makedirs(target, exist_ok=True)
    for filename in TEMPLATE_FILES:
        with open(os.path.join(TEMPLATE_DIR, filename), "r", encoding="utf-8") as source:
            content = source.read().replace("{{name}}", name)
        with open(os.path.join(target, filename), "x", encoding="utf-8") as destination:
            destination.write(content)
    return target


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point of the ``proton`` command; returns the exit code."""
    parser = argparse.ArgumentParser(prog="proton", description="Proton command line tool.")
    parser.add_argument("--version", action="version", version="proton " + __version__)
    commands = parser.add_subparsers(dest="command", metavar="command")
    new = commands.add_parser("new", help="create a new project")
    new.add_argument("name", help="name of the folder to create")
    args = parser.parse_args(argv)

    if args.command != "new":
        parser.print_help()
        return 2
    try:
        create_project(args.name)
    except (ValueError, OSError) as error:
        print("proton: error: %s" % error, file=sys.stderr)
        return 1
    print("Created %s\n\nNext steps:\n  cd %s\n  python main.py" % (args.name, args.name))
    return 0
