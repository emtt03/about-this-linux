"""Desktop preferences, live theme notifications and GTK styles."""
from __future__ import annotations

import configparser
import os
import re
import sys
from pathlib import Path
from threading import Thread

from .common import probe, run_cmd
from .gtk_support import Gio, GLib, Gtk
from .inventory import _desktop_raw


_DARK_NAME_HINTS = ("dark", "night", "black", "mocha", "macchiato", "dracula")


def name_is_dark(name: str) -> bool:
    return any(hint in name.lower() for hint in _DARK_NAME_HINTS)


def _from_env() -> bool | None:
    theme = os.environ.get("GTK_THEME", "")
    return True if theme and name_is_dark(theme) else None


def gnome_settings():
    """Look up the schema first. Gio.Settings.new aborts if it is missing."""
    if Gio is None:
        return None
    source = Gio.SettingsSchemaSource.get_default()
    schema = source.lookup("org.gnome.desktop.interface", True) if source else None
    return Gio.Settings.new_full(schema, None, None) if schema else None


def _from_gsettings() -> bool | None:
    interface = gnome_settings()
    if interface:
        schema = interface.props.settings_schema
        if schema.has_key("color-scheme"):
            scheme = interface.get_string("color-scheme")
            if scheme in ("prefer-dark", "prefer-light"):
                return scheme == "prefer-dark"
        if schema.has_key("gtk-theme") and name_is_dark(interface.get_string("gtk-theme")):
            return True
        return None

    return None


def _from_portal() -> bool | None:
    """Ask xdg-desktop-portal (works on most desktops and compositors)."""
    out = run_cmd(
        [
            "gdbus", "call", "--session",
            "--dest", "org.freedesktop.portal.Desktop",
            "--object-path", "/org/freedesktop/portal/desktop",
            "--method", "org.freedesktop.portal.Settings.Read",
            "org.freedesktop.appearance", "color-scheme",
        ],
        timeout=1.5,
    )
    match = re.search(r"uint32 (\d)", out)
    if match:
        return {"1": True, "2": False}.get(match.group(1))
    return None


def _from_gtk_ini() -> bool | None:
    parser = configparser.RawConfigParser(strict=False)
    try:
        parser.read(Path.home() / ".config/gtk-3.0/settings.ini", encoding="utf-8")
        section = parser["Settings"]
    except (configparser.Error, KeyError, OSError):
        return None
    if section.get("gtk-application-prefer-dark-theme", "").strip().lower() in ("1", "true"):
        return True
    return True if name_is_dark(section.get("gtk-theme-name", "")) else None


def _from_kde() -> bool | None:
    """Plasma: judge by the actual window background, so custom schemes work too."""
    parser = configparser.RawConfigParser(strict=False)
    try:
        parser.read(Path.home() / ".config/kdeglobals", encoding="utf-8")
    except (configparser.Error, OSError):
        return None
    try:
        r, g, b = (int(c) for c in parser.get("Colors:Window", "BackgroundNormal").split(",")[:3])
        return (0.299 * r + 0.587 * g + 0.114 * b) < 128
    except (configparser.Error, ValueError):
        pass
    try:
        return True if "dark" in parser.get("General", "ColorScheme").lower() else None
    except configparser.Error:
        return None


def detect_dark() -> bool | None:
    """True/False when a preference is found, None when we could not tell."""
    probes = [_from_env, _from_portal, _from_gsettings, _from_gtk_ini, _from_kde]
    if "gnome" in _desktop_raw().lower():
        probes[1], probes[2] = probes[2], probes[1]
    if "kde" in _desktop_raw().lower():  # on Plasma its own settings are the truth
        probes.insert(1, probes.pop())
    for reader in probes:
        result = probe(reader)
        if result is not None:
            return result
    return None


PALETTES = {
    "dark": {
        "card_bg": "#242426", "card_border": "#38383c", "title": "#ffffff",
        "subtitle": "#98989d", "label": "#f2f2f7", "value": "#aeaeb2",
        "footer": "#99999f", "btn_bg": "#3f3f43", "btn_hover": "#48484c",
        "btn_active": "#2c2c2e", "btn_text": "#ffffff",
        "close_bg": "#363639", "close_fg": "#aeaeb2", "section": "#99999f",
    },
    "light": {
        "card_bg": "#f5f5f7", "card_border": "#d1d1d6", "title": "#1d1d1f",
        "subtitle": "#626267", "label": "#1d1d1f", "value": "#515154",
        "footer": "#66666c", "btn_bg": "#e6e6ea", "btn_hover": "#dadade",
        "btn_active": "#dcdce0", "btn_text": "#1d1d1f",
        "close_bg": "#e5e5ea", "close_fg": "#626267", "section": "#66666c",
    },
}

FONT = 'Inter, "Noto Sans", Cantarell, sans-serif'


def build_css(dark: bool, composited: bool = True) -> str:
    p = PALETTES["dark" if dark else "light"]
    radius = "12px" if composited else "0px"  # no compositor: rounded corners would show black
    return f"""
window, decoration {{
    background-color: transparent;
    box-shadow: none;
    border: none;
    margin: 0px;
}}
box.atl-card {{
    background-color: {p['card_bg']};
    border-radius: {radius};
    border: 1px solid {p['card_border']};
}}
label {{ font-family: {FONT}; }}
label.atl-title {{ color: {p['title']}; font-size: 17px; font-weight: 700; }}
label.atl-sub {{ color: {p['subtitle']}; font-size: 11px; }}
label.atl-key {{ color: {p['label']}; font-size: 11.5px; font-weight: 400; }}
label.atl-val {{ color: {p['value']}; font-size: 11.5px; }}
label.atl-section {{ color: {p['section']}; font-size: 10.5px; font-weight: 700; }}
label.atl-footer {{ color: {p['footer']}; font-size: 9.5px; }}
scrolledwindow, scrolledwindow viewport {{ background-color: transparent; }}
button.close-btn {{
    background: {p['close_bg']};
    color: {p['close_fg']};
    border: none;
    border-radius: 99px;
    min-width: 22px;
    min-height: 22px;
    padding: 0px;
    font-size: 11px;
    box-shadow: none;
}}
button.close-btn:hover {{ background: #b52c34; color: #ffffff; }}
button.atl-btn {{
    background-color: {p['btn_bg']};
    background-image: none;
    color: {p['btn_text']};
    border: none;
    border-radius: 7px;
    padding: 4px 16px;
    font-size: 12px;
    font-weight: 400;
    box-shadow: none;
}}
button.atl-btn:hover {{ background-color: {p['btn_hover']}; }}
button.atl-btn:active {{ background-color: {p['btn_active']}; }}
"""

def gtk_dark() -> bool:
    settings = Gtk.Settings.get_default()
    if settings is None:
        return False
    return bool(settings.get_property("gtk-application-prefer-dark-theme")) or name_is_dark(
        settings.get_property("gtk-theme-name") or ""
    )


class ThemeWatcher:
    """Own a single stylesheet and disconnect all desktop signals on close."""

    def __init__(self, window, preference: str, composited: bool):
        self.screen = window.get_screen()
        self.composited = composited
        self.provider = Gtk.CssProvider()
        self.handlers = []
        self.bus = None
        self.subscription = None
        self.pending = 0
        self.closed = False
        self.dark = None
        self.revision = 0
        # Paint immediately from GTK, then resolve other desktop settings off-thread.
        self.apply(gtk_dark() if preference == "auto" else preference == "dark")
        Gtk.StyleContext.add_provider_for_screen(
            self.screen, self.provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        window.connect("destroy", self.close)
        if preference == "auto":
            self.watch()
            self.refresh()

    def apply(self, dark: bool) -> None:
        if dark == self.dark:
            return
        try:
            self.provider.load_from_data(build_css(dark, self.composited).encode())
        except GLib.Error as exc:
            print(f"about-this-linux: {exc.message}", file=sys.stderr)
        else:
            self.dark = dark

    def watch(self) -> None:
        settings = Gtk.Settings.get_default()
        if settings:
            for key in ("gtk-theme-name", "gtk-application-prefer-dark-theme"):
                self.listen(settings, "notify::" + key)

        interface = gnome_settings()
        if interface:
            schema = interface.props.settings_schema
            for key in ("color-scheme", "gtk-theme"):
                if schema.has_key(key):
                    self.listen(interface, "changed::" + key)
                    interface.get_string(key)  # subscribe by reading after connect

        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            self.subscription = self.bus.signal_subscribe(
                "org.freedesktop.portal.Desktop", "org.freedesktop.portal.Settings",
                "SettingChanged", "/org/freedesktop/portal/desktop",
                "org.freedesktop.appearance", Gio.DBusSignalFlags.NONE, self.portal_changed,
            )
        except GLib.Error:
            pass  # GTK settings remain available without a session bus.

    def listen(self, obj, signal: str) -> None:
        self.handlers.append((obj, obj.connect(signal, self.changed)))

    def portal_changed(self, bus, sender, path, interface, signal, parameters):
        if parameters.unpack()[1] == "color-scheme":
            self.changed()

    def changed(self, *_args):
        # One desktop change can emit several notifications in rapid succession.
        if self.closed:
            return
        self.revision += 1
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(120, self.refresh)

    def refresh(self):
        self.pending = 0
        revision = self.revision

        def read_desktop():
            # Subprocesses may block. Only the GTK thread may update the CSS.
            GLib.idle_add(self.finish, revision, detect_dark())

        Thread(target=read_desktop, daemon=True).start()
        return GLib.SOURCE_REMOVE

    def finish(self, revision, result):
        if not self.closed and revision == self.revision:
            self.apply(gtk_dark() if result is None else result)
        return GLib.SOURCE_REMOVE

    def close(self, _window):
        if self.closed:
            return
        self.closed = True
        if self.pending:
            GLib.source_remove(self.pending)
        for obj, handler in self.handlers:
            obj.disconnect(handler)
        self.handlers.clear()
        if self.bus and self.subscription is not None:
            self.bus.signal_unsubscribe(self.subscription)
        self.bus = None
        Gtk.StyleContext.remove_provider_for_screen(self.screen, self.provider)
