# About This Linux

**English** · [Español](README.es.md) · [Downloads](https://github.com/emtt03/about-this-linux/releases/tag/v1.0.0)

**1.0.0** · Linux · Python 3.10+ · GTK 3 · [MIT License](LICENSE)

About This Linux shows the computer model, processor, graphics, RAM, startup disk and Linux distribution in one window. It also provides plain-text and JSON reports in the terminal, including over SSH.

| Light theme | Dark theme |
| :---: | :---: |
| ![About This Linux on a ThinkPad running Fedora in light mode](assets/light.png) | ![About This Linux on the same ThinkPad in dark mode](assets/dark.png) |

## Features

- The illustration reflects whether the computer is a laptop or desktop.
- The interface supports English and Spanish and follows the desktop’s light or dark theme.
- Memory details include capacity and RAM type when the system makes it available.
- **More Info** opens the desktop’s system settings or a built-in view with system, display and storage details.

## Installation

Download the package for your distribution and run the command from the folder where you saved it.

| Distribution | Download | Command |
| --- | --- | --- |
| Debian, Ubuntu, Raspberry Pi OS | [DEB](https://github.com/emtt03/about-this-linux/releases/download/v1.0.0/about-this-linux_1.0.0-1_all.deb) | `sudo apt install ./about-this-linux_1.0.0-1_all.deb` |
| Fedora | [RPM](https://github.com/emtt03/about-this-linux/releases/download/v1.0.0/about-this-linux-1.0.0-1.noarch.rpm) | `sudo dnf install ./about-this-linux-1.0.0-1.noarch.rpm` |

### Per-user installation

With the [requirements](#requirements) installed, extract the source archive and run `sh install.sh` from the project folder without `sudo`. To uninstall, run `sh uninstall.sh` from the same folder.

To try the app without installing it, run `python3 about-this-linux.py`.

### Launch the app

Open **About This Linux** from the applications menu or run `ablinux`. If your shell cannot find the command after a per-user installation, run `~/.local/bin/ablinux` or add `~/.local/bin` to your `PATH`.

## Command-line interface

Both `ablinux` and `about-this-linux` support the same options.

| Option | Description |
| --- | --- |
| `--text` | Plain-text report |
| `--json` | Structured JSON output |
| `--lang` | Interface and text report language (`en`, `es`) |
| `--theme` | Desktop preference (`auto`), light (`light`) or dark (`dark`) |
| `--version` | Application version |
| `--help` | Command-line help |

## Requirements

Terminal reports require only Python 3.10 or later. The graphical interface uses GTK 3 (3.22 or later), PyGObject and librsvg for the illustrations.

| Distribution | Graphical interface packages |
| --- | --- |
| Debian and derivatives | `python3-gi` `gir1.2-gtk-3.0` `librsvg2-common` |
| Fedora | `python3-gobject` `gtk3` `librsvg2` |
| Arch Linux and derivatives | `python-gobject` `gtk3` `librsvg` |

[Packaging](packaging/README.md) · [Changelog](CHANGELOG.md) · [Issues](https://github.com/emtt03/about-this-linux/issues) · [Emtt03](https://github.com/emtt03)
