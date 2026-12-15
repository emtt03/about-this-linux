"""Command-line entry point."""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict

from . import __version__
from .inventory import collect
from .report import format_text, get_strings


def emit(text: str) -> None:
    """print() that stays silent when the reader goes away (``about-this-linux --text | head``)."""
    try:
        print(text)
        sys.stdout.flush()
    except BrokenPipeError:
        with open(os.devnull, "w") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="about-this-linux",
        description="Show a compact 'About This Linux' card for Linux.",
    )
    parser.add_argument("--theme", choices=("auto", "light", "dark"), default="auto",
                        help="force light or dark mode (default: follow the desktop)")
    parser.add_argument("--lang", choices=("es", "en"),
                        help="interface language, e.g. en or es (default: from locale)")
    parser.add_argument("--text", action="store_true",
                        help="print a plain-text report and exit (no GUI)")
    parser.add_argument("--json", action="store_true",
                        help="print the collected information as JSON and exit (no GUI)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.json:
        emit(json.dumps(asdict(collect()), ensure_ascii=False, indent=2))
        return 0

    if not args.text:
        from .gtk_support import GTK_HELP, HAVE_GTK
        from .gui import gui_available, run_gui

        if gui_available():
            return run_gui(theme=args.theme, lang=args.lang)
        message = GTK_HELP if not HAVE_GTK else "about-this-linux: no display found."
        print(message, file=sys.stderr)

    emit(format_text(collect(), get_strings(args.lang)))
    return 0
