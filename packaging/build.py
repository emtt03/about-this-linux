#!/usr/bin/env python3
"""Generate distribution packages without installing into the host system."""
import argparse
import hashlib
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "dist"
NAME = "about-this-linux"
DESKTOP = "dev.aboutthislinux.AboutThisLinux.desktop"
VERSION = re.search(r'__version__ = "([0-9]+\.[0-9]+\.[0-9]+)"',
                    (ROOT / "about_linux/__init__.py").read_text())[1]


def write(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    target.chmod(0o644)


def stage(tree, kind):
    """Use the same code, launchers, desktop entry and artwork in every package."""
    usr = tree / "usr"
    share = usr / "share"
    app = share / NAME
    if kind == "appimage":
        copy(ROOT / (NAME + ".py"), app / (NAME + ".py"))
    for path in sorted((ROOT / "about_linux").glob("*.py")):
        copy(path, app / "about_linux" / path.name)
    icon = ROOT / "assets" / (NAME + ".svg")
    copy(icon, share / "icons/hicolor/scalable/apps" / icon.name)
    entry = share / "applications" / DESKTOP
    copy(ROOT / DESKTOP, entry)
    if shutil.which("desktop-file-validate"):
        subprocess.run(["desktop-file-validate", entry], check=True)
    if kind == "deb":
        copy(ROOT / "LICENSE", share / "doc" / NAME / "copyright")
    else:
        copy(ROOT / "LICENSE", share / "licenses" / NAME / "LICENSE")
    if kind == "appimage":
        copy(icon, tree / icon.name)
        copy(entry, tree / DESKTOP)
        return
    # Resolve the short symlink too. Both entry points run the same package.
    write(usr / "bin" / NAME, """#!/usr/bin/python3 -B
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "share/about-this-linux"))
from about_linux.cli import main

raise SystemExit(main())
""", 0o755)
    (usr / "bin/ablinux").symlink_to(NAME)


def deb(tmp):
    tree = tmp / "package"
    stage(tree, "deb")
    write(tree / "DEBIAN/control", f"""Package: {NAME}
Version: {VERSION}-1
Section: utils
Priority: optional
Architecture: all
Maintainer: Emtt03
Homepage: https://github.com/emtt03/about-this-linux
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0 (>= 3.22), librsvg2-common
Suggests: pciutils
Description: Compact Linux system information viewer
 Displays hardware and distribution information using GTK 3.
 Supports text and JSON reports as well as English and Spanish.
""")
    dest = tmp / f"{NAME}_{VERSION}-1_all.deb"
    subprocess.run(["dpkg-deb", "--root-owner-group", "--build", tree, dest], check=True)
    return dest


def rpm(tmp):
    for folder in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS"):
        (tmp / folder).mkdir()
    tree = tmp / f"{NAME}-{VERSION}"
    stage(tree, "rpm")
    with tarfile.open(tmp / "SOURCES" / (tree.name + ".tar.gz"), "w:gz") as archive:
        archive.add(tree, arcname=tree.name)
    spec = tmp / "SPECS" / (NAME + ".spec")
    write(spec, (HERE / spec.name).read_text().replace("@VERSION@", VERSION))
    subprocess.run(["rpmbuild", "--define", f"_topdir {tmp}", "-bb", spec], check=True)
    return next((tmp / "RPMS/noarch").glob(f"{NAME}-{VERSION}-*.noarch.rpm"))


def appimage(tmp):
    arch = platform.machine()
    targets = {"x86_64": ("amd64", "x86_64-linux-gnu"),
               "aarch64": ("arm64", "aarch64-linux-gnu")}
    if arch not in targets:
        raise SystemExit(f"Arquitectura sin receta AppImage: {arch}")
    deb_arch, triplet = targets[arch]
    stage(tmp / "AppDir", "appimage")
    template = (HERE / "AppImageBuilder.yml").read_text()
    for key, value in {"VERSION": VERSION, "ARCH": arch, "DEBARCH": deb_arch,
                       "TRIPLET": triplet}.items():
        template = template.replace(f"@{key}@", value)
    write(tmp / "AppImageBuilder.yml", template)
    subprocess.run(["appimage-builder", "--recipe", "AppImageBuilder.yml", "--skip-tests"],
                   cwd=tmp, check=True)
    return tmp / f"About-This-Linux-{VERSION}-{arch}.AppImage"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("format", choices=("deb", "rpm", "appimage"))
    kind = parser.parse_args().format
    tool = {"deb": "dpkg-deb", "rpm": "rpmbuild", "appimage": "appimage-builder"}[kind]
    if not shutil.which(tool):
        raise SystemExit(f"Falta {tool}. Consulta packaging/README.md.")
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ablinux-") as folder:
        built = {"deb": deb, "rpm": rpm, "appimage": appimage}[kind](Path(folder))
        package = OUT / built.name
        shutil.copy2(built, package)
    sums = []
    for path in sorted(OUT.iterdir()):
        if path.suffix in (".deb", ".rpm", ".AppImage") and path.is_file():
            with path.open("rb") as stream:
                digest = hashlib.sha256()
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
            sums.append(f"{digest.hexdigest()}  {path.name}\n")
    write(OUT / "SHA256SUMS", "".join(sums))
    print(package)


if __name__ == "__main__":
    main()
