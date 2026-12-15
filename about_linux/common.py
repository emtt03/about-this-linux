"""Shared file and command readers. No GUI dependencies."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable, TypeVar

T = TypeVar("T")


def probe(reader: Callable[[], T], fallback=None):
    """Isolate optional system readers so a failed field leaves the rest usable."""
    try:
        return reader()
    except Exception:
        # Each reader crosses a boundary with drivers, firmware or external tools.
        logging.getLogger(__name__).debug("Reader failed: %s", reader, exc_info=True)
        return fallback


_EXTRA_BIN_DIRS = ("/usr/sbin", "/sbin", "/usr/local/sbin")


def read_text(path: str | Path) -> str:
    """Return the stripped contents of a file, or '' if it cannot be read."""
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip("\x00 \t\r\n")
    except OSError:
        return ""


def read_bytes(path: str | Path) -> bytes:
    try:
        return Path(path).read_bytes()
    except OSError:
        return b""


def find_exe(name: str) -> str | None:
    """Like shutil.which, but also looks in sbin: lspci & co. are often missing from user PATHs."""
    search = os.pathsep.join([os.environ.get("PATH", ""), *_EXTRA_BIN_DIRS])
    return shutil.which(name, path=search)


def run_cmd(args: list[str], timeout: float = 1.5) -> str:
    """Run a command (no shell, C locale) and return its stdout, or '' on any failure."""
    exe = find_exe(args[0])
    if not exe:
        return ""
    try:
        proc = subprocess.run(
            [exe, *args[1:]],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
            env={**os.environ, "LC_ALL": "C"},  # so lscpu & co. never answer in translation
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout.strip() if proc.returncode == 0 else ""


def devicetree(prop: str) -> str:
    """A string property of the device tree (ARM boards: Raspberry Pi, etc.)."""
    raw = read_bytes(Path("/proc/device-tree") / prop)
    return raw.split(b"\0")[0].decode("utf-8", "replace").strip()
