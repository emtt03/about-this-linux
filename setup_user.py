"""Per-user desktop integration. Only replace files from our verified manifest."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

if sys.version_info < (3, 10):
    sys.exit("Python 3.10+ required / Se necesita Python 3.10 o posterior.")

from about_linux import APP_ID, __version__
from about_linux.report import detect_language

SOURCE = Path(__file__).resolve().parent
HOME = Path.home()
DATA = Path(os.environ.get("XDG_DATA_HOME", ""))
if not DATA.is_absolute():
    DATA = HOME / ".local/share"
NAME = "about-this-linux"
COMMAND = HOME / ".local/bin" / NAME
ENTRY = DATA / "applications" / (APP_ID + ".desktop")
ICON = DATA / "icons/hicolor/scalable/apps" / (NAME + ".svg")
RECORD = DATA / NAME / "installed.json"
SHORT = COMMAND.with_name("ablinux")
# A small launcher forwards arguments and exit status to the same zipapp.
LAUNCHER = b'#!/bin/sh\nexec "$HOME/.local/bin/about-this-linux" "$@"\n'
LEGACY_TARGETS = (COMMAND, ICON, ENTRY)
TARGETS = (*LEGACY_TARGETS, SHORT)
SPANISH = detect_language() == "es"


def tr(es, en):
    return es if SPANISH else en


def check_dependencies():
    """Check the interpreter that the installed launcher will actually use."""
    from about_linux.gtk_support import HAVE_GTK, GTK_HELP, Gtk, GdkPixbuf
    if not HAVE_GTK or Gtk.get_minor_version() < 22:
        sys.exit(GTK_HELP + "\nGTK 3.22+")
    try:
        GdkPixbuf.Pixbuf.new_from_file(str(SOURCE / "assets" / ICON.name))
    except Exception as exc:
        sys.exit(f"SVG / librsvg: {exc}\n{GTK_HELP}")
    print(f"Python {sys.version.split()[0]} · GTK 3.{Gtk.get_minor_version()} · SVG OK")


def executable():
    """Build a standalone Python zipapp using only the distributed sources."""
    stream = io.BytesIO()
    stream.write(f"#!{sys.executable}\n".encode())
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(SOURCE / (NAME + ".py"), "__main__.py")
        for module in sorted((SOURCE / "about_linux").glob("*.py")):
            archive.write(module, "about_linux/" + module.name)
        if (SOURCE / "LICENSE").exists():
            archive.write(SOURCE / "LICENSE", "LICENSE")
    return stream.getvalue()


def desktop_entry():
    """Quote the absolute command for desktop launchers with a minimal PATH."""
    path = str(COMMAND)
    if any(c in path for c in "\n\r\t"):
        raise ValueError("Unsupported home directory")
    escaped = "".join("\\" + c if c in '\\"$`' else c for c in path)
    escaped = escaped.replace("\\", "\\\\").replace("%", "%%")
    template = (SOURCE / ENTRY.name).read_text(encoding="utf-8")
    return template.replace("Exec=" + NAME, f'Exec="{escaped}"').encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def previous_files():
    """Use fixed destination paths. Never treat manifest keys as deletion paths."""
    if RECORD.is_symlink():
        raise ValueError(str(RECORD))
    if not RECORD.exists():
        return {}
    record = json.loads(RECORD.read_text())
    if not isinstance(record, dict) or record.get("id") != APP_ID:
        raise ValueError(str(RECORD))
    files = record.get("files")
    # Version 0.5.0 registered only the original three paths.
    layouts = [{str(p) for p in paths} for paths in (LEGACY_TARGETS, TARGETS)]
    if not isinstance(files, dict) or set(files) not in layouts:
        raise ValueError(str(RECORD))
    return files


def write_file(path, data, mode):
    """Replace one file atomically, including on an upgrade."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        staged = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            staged.chmod(mode)
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def update(payload, previous):
    """Abort on collisions and roll back earlier writes after an I/O failure."""
    before = {}
    # During legacy removal ignore unrelated files at the new launcher path.
    paths = [p for p in TARGETS if p in payload or str(p) in previous]
    paths.append(RECORD)
    for path in paths:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(str(path))
        if not path.exists():
            continue
        data = path.read_bytes()
        if path != RECORD and previous.get(str(path)) != digest(data):
            raise ValueError(tr("Archivo ajeno o modificado", "Unowned or modified file") + f" — {path}")
        before[path] = (data, path.stat().st_mode & 0o777)
    changed = []
    try:
        for path in paths:
            if path in payload:
                write_file(path, payload[path], 0o755 if path in (COMMAND, SHORT) else 0o644)
            elif path in before:
                path.unlink()
            else:
                continue
            changed.append(path)
    except OSError:
        for path in reversed(changed):
            if path in before:
                write_file(path, *before[path])
            else:
                path.unlink(missing_ok=True)
        raise


def refresh():
    """Desktop caches are optional. Their absence must not break installation."""
    for name, args in [
        ("update-desktop-database", [str(ENTRY.parent)]),
        ("gtk-update-icon-cache", ["-f", "-t", str(DATA / "icons/hicolor")]),
    ]:
        if shutil.which(name):
            try:
                subprocess.run([name, *args], timeout=10, check=False,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except (OSError, subprocess.TimeoutExpired):
                continue


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("install", "uninstall"))
    parser.add_argument("--check", action="store_true", help="Check dependencies and exit")
    args = parser.parse_args()
    if args.check:
        check_dependencies()
        return
    if os.geteuid() == 0:
        sys.exit(tr("Ejecuta sin sudo.", "Run without sudo."))
    previous = previous_files()
    if args.action == "install":
        check_dependencies()
        payload = {COMMAND: executable(), SHORT: LAUNCHER,
                   ICON: (SOURCE / "assets" / ICON.name).read_bytes(),
                   ENTRY: desktop_entry()}
        record = {"id": APP_ID, "version": __version__,
                  "files": {str(p): digest(data) for p, data in payload.items()}}
        payload[RECORD] = json.dumps(record, indent=2).encode()
        update(payload, previous)
        print(tr("Instalado", "Installed"), "· About This Linux", __version__, "·", SHORT)
    elif previous:
        update({}, previous)
        if not any(RECORD.parent.iterdir()):
            RECORD.parent.rmdir()
        print(tr("Desinstalado", "Uninstalled"), "· About This Linux")
    else:
        print(tr("Sin instalación registrada.", "No installation found."))
        return
    refresh()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(f"About This Linux — {error}")
