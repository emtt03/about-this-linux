"""GTK 3 card, native settings integration and detail view."""
from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from threading import Thread

from . import APP_ID, __version__
from .artwork import make_illustration
from .common import probe
from .gtk_support import Gdk, Gio, GLib, Gtk, HAVE_GTK, Pango
from .inventory import Display, SystemInfo, _desktop_raw, collect, diagonal_inches
from .report import detail_rows, get_strings, main_rows, subtitle_text
from .theme import ThemeWatcher


CARD_WIDTH = 280

# desktop-name fragment -> commands that open its "About" page (first one installed wins)
SETTINGS_COMMANDS = (
    ("gnome", [["gnome-control-center", "system", "about"], ["gnome-control-center", "info-overview"]]),
    ("unity", [["gnome-control-center", "info"]]),
    ("budgie", [["gnome-control-center", "system", "about"], ["gnome-control-center", "info-overview"]]),
    ("kde", [["systemsettings", "kcm_about-distro"], ["kinfocenter"]]),
    ("plasma", [["systemsettings", "kcm_about-distro"], ["kinfocenter"]]),
    ("cinnamon", [["cinnamon-settings", "info"]]),
    ("xfce", [["xfce4-about"]]),
    ("lxqt", [["lxqt-about"]]),
    ("cosmic", [["cosmic-settings", "about"]]),
)


def open_system_settings() -> bool:
    """Open the desktop's own About page. Returns False if there isn't one."""
    desktop = _desktop_raw().lower()
    for fragment, commands in SETTINGS_COMMANDS:
        if fragment not in desktop:
            continue
        for cmd in commands:
            if not shutil.which(cmd[0]):
                continue
            try:
                process = subprocess.Popen(
                    cmd,
                    start_new_session=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except OSError:
                continue
            Thread(target=process.wait, daemon=True).start()
            return True
    return False


def center_in_area(area: Gdk.Rectangle, width: int, height: int) -> tuple[int, int]:
    """Center in logical pixels, including panel offsets and negative origins."""
    return (area.x + max(0, (area.width - width) // 2),
            area.y + max(0, (area.height - height) // 2))


def gui_available() -> bool:
    return HAVE_GTK and Gdk.Display.get_default() is not None


def displays_from_gdk(laptop: bool) -> tuple[Display, ...]:
    """Fallback when the kernel does not expose the screens (some VMs, odd drivers)."""
    display = Gdk.Display.get_default()
    count = display.get_n_monitors() if display else 0
    found = []
    for index in range(count):
        monitor = display.get_monitor(index)
        geometry, scale = monitor.get_geometry(), monitor.get_scale_factor()
        inches = diagonal_inches(monitor.get_width_mm(), monitor.get_height_mm())
        found.append(
            Display(
                name=monitor.get_model() or "",
                connector=f"Display {index + 1}",
                width=geometry.width * scale,
                height=geometry.height * scale,
                inches=round(inches, 1) if inches else None,
                builtin=laptop and count == 1,
            )
        )
    return tuple(found)


def make_label(
    text: str,
    css_class: str,
    halign: Gtk.Align | None = None,
    *,
    selectable: bool = False,
    wrap: bool = False,
) -> Gtk.Label:
    halign = Gtk.Align.CENTER if halign is None else halign
    label = Gtk.Label(label=text)
    label.get_style_context().add_class(css_class)
    label.set_halign(halign)
    label.set_valign(Gtk.Align.START)
    if wrap:
        label.set_line_wrap(True)
        label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        # Leave more room for hardware names. Break unspaced identifiers only
        # when a whole word cannot fit, and never discard text with ellipses.
        widths = {"atl-key": 14, "atl-val": 20, "atl-title": 22}
        label.set_max_width_chars(widths.get(css_class, 28))
        if css_class == "atl-key":
            label.set_xalign(1)
            label.set_justify(Gtk.Justification.RIGHT)
        elif css_class == "atl-val":
            label.set_hexpand(True)
            label.set_xalign(0)
        else:
            label.set_xalign(0.5)
    if selectable:
        label.set_selectable(True)
        label.set_can_focus(True)
    return label


def make_grid(rows: list[tuple[str, str | None]]) -> Gtk.Grid:
    """Align field names to the right and values to the left.

    A row whose value is None is a section heading spanning both columns.
    """
    grid = Gtk.Grid(column_spacing=10, row_spacing=9, hexpand=True)
    for index, (key, value) in enumerate(rows):
        if value is None:
            heading = make_label(key, "atl-section")
            heading.set_margin_top(8 if index else 0)
            grid.attach(heading, 0, index, 2, 1)
            continue
        grid.attach(make_label(key, "atl-key", Gtk.Align.END, wrap=True), 0, index, 1, 1)
        grid.attach(make_label(value, "atl-val", Gtk.Align.FILL, selectable=True, wrap=True),
                    1, index, 1, 1)
    return grid


_WindowBase = Gtk.ApplicationWindow if HAVE_GTK else object
_AppBase = Gtk.Application if HAVE_GTK else object


class AboutWindow(_WindowBase):
    def __init__(self, app: Gtk.Application, tr: dict[str, str], theme: str):
        super().__init__(application=app, title=tr["win_title"])
        self.tr = tr
        self.closed = False
        self.connect("destroy", self._on_destroy)

        self.set_decorated(False)
        self.set_resizable(False)
        # Dialog hint: tiling window managers float it instead of tiling it.
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        # The portable copy has no installed icon theme entry.
        icon = Path(__file__).resolve().parents[1] / "assets/about-this-linux.svg"
        if icon.is_file():
            try:
                self.set_icon_from_file(str(icon))
            except GLib.Error:
                self.set_icon_name("computer")
        else:
            self.set_icon_name("about-this-linux")

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        composited = visual is not None and screen.is_composited()
        if composited:
            self.set_visual(visual)
        self.set_app_paintable(True)
        self.theme = ThemeWatcher(self, theme, composited)

        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self._on_press)
        self.connect("key-press-event", self._on_key)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.get_style_context().add_class("atl-card")
        display = self.get_display()
        monitor = display.get_primary_monitor()
        if monitor is None and display.get_n_monitors():
            monitor = display.get_monitor(0)
        area = self.workarea = monitor.get_workarea() if monitor else None
        width = min(CARD_WIDTH, max(220, area.width - 24)) if area else CARD_WIDTH
        self.page_width = width - 2  # one CSS border pixel on either side
        self.page_height = max(120, area.height - 80) if area else 560
        card.set_size_request(width, -1)
        self.add(card)

        top_bar = Gtk.Box()
        top_bar.set_margin_top(10)
        top_bar.set_margin_end(10)
        close = Gtk.Button(label="✕")
        close.get_style_context().add_class("close-btn")
        close.set_tooltip_text(tr["close"])
        close.get_accessible().set_name(tr["close"])
        close.set_focus_on_click(False)
        close.connect("clicked", lambda _b: self.close())
        top_bar.pack_end(close, False, False, 0)
        card.pack_start(top_bar, False, False, 0)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(150)
        self.stack.set_interpolate_size(True)
        self.stack.set_hhomogeneous(False)
        self.stack.set_vhomogeneous(False)
        card.pack_start(self.stack, True, True, 0)

    def _on_destroy(self, _window):
        self.closed = True
        self.info = None

    def load(self) -> None:
        """Run system probes off the GTK loop. A slow command cannot block closing."""
        def read_inventory():
            info = probe(collect)
            GLib.idle_add(self._show_inventory, info)

        Thread(target=read_inventory, name="inventory", daemon=True).start()

    def _show_inventory(self, info: SystemInfo | None):
        """Only the GTK thread accesses widgets and display geometry."""
        if self.closed:
            return GLib.SOURCE_REMOVE
        if info is None:
            self.stack.add_named(make_label(self.tr["load_error"], "atl-val", wrap=True), "error")
            page = "error"
        else:
            if not info.displays:
                monitors = probe(lambda: displays_from_gdk(info.laptop), ())
                info = replace(info, displays=monitors)
            self.info = info
            self._add_page(self._build_main_page(), "main")
            page = "main"
        self.stack.show_all()
        self.stack.set_visible_child_name(page)
        self._present_initial()
        return GLib.SOURCE_REMOVE

    def _present_initial(self) -> None:
        """Map once at the final size. Leave later moves to the user."""
        card = self.get_child()
        card.show_all()
        area = self.workarea
        # Wayland compositors place top-level windows. Do not force X11 or
        # repeatedly move a window when its content changes.
        if area and self.get_display().__gtype__.name == "GdkX11Display":
            _, size = card.get_preferred_size()
            self.move(*center_in_area(area, size.width, size.height))
        else:
            self.set_position(Gtk.WindowPosition.CENTER)
        self.present()

    def _add_page(self, page: Gtk.Box, name: str) -> None:
        """Let GTK size short pages directly. Scroll only on real overflow."""
        # Parent the page before measuring so labels use the card's CSS.
        # Measuring at the intended width accounts for line breaks and margins.
        self.stack.add_named(page, name)
        page.show_all()
        _, natural_height = page.get_preferred_height_for_width(self.page_width)
        if natural_height <= self.page_height:
            return

        # The work area is a limit, not the desired height of every page.
        self.stack.remove(page)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_shadow_type(Gtk.ShadowType.NONE)
        scroll.set_min_content_height(self.page_height)
        scroll.add(page)
        self.stack.add_named(scroll, name)
        scroll.show_all()

    @staticmethod
    def _page() -> Gtk.Box:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        page.set_margin_start(18)
        page.set_margin_end(18)
        page.set_margin_bottom(22)
        return page

    def _build_main_page(self) -> Gtk.Box:
        info, tr = self.info, self.tr
        page = self._page()

        image = make_illustration(info.laptop, self.get_scale_factor())
        image.set_margin_bottom(12)
        page.pack_start(image, False, False, 0)

        title = make_label(info.model, "atl-title", wrap=True)
        title.set_justify(Gtk.Justification.CENTER)
        page.pack_start(title, False, False, 0)

        subtitle = make_label(subtitle_text(info, tr), "atl-sub", wrap=True)
        subtitle.set_justify(Gtk.Justification.CENTER)
        subtitle.set_margin_bottom(18)
        page.pack_start(subtitle, False, False, 0)

        page.pack_start(make_grid(main_rows(info, tr)), False, False, 0)

        button = Gtk.Button(label=tr["more_info"])
        button.get_style_context().add_class("atl-btn")
        button.connect("clicked", self._on_more_info)
        box = Gtk.Box(halign=Gtk.Align.CENTER)
        box.set_margin_top(20)
        box.pack_start(button, False, False, 0)
        page.pack_start(box, False, False, 0)

        footer = make_label(tr["footer"].format(version=__version__), "atl-footer", wrap=True)
        footer.set_justify(Gtk.Justification.CENTER)
        footer.set_margin_top(14)
        page.pack_start(footer, False, False, 0)
        return page

    def _build_details_page(self) -> Gtk.Box:
        info, tr = self.info, self.tr
        page = self._page()

        title = make_label(tr["more_info"].rstrip("."), "atl-title")
        title.set_margin_top(12)
        title.set_margin_bottom(16)
        page.pack_start(title, False, False, 0)

        page.pack_start(make_grid(detail_rows(info, tr)), False, False, 0)

        back = Gtk.Button(label=tr["back"])
        back.get_style_context().add_class("atl-btn")
        back.connect("clicked", lambda _b: self.stack.set_visible_child_name("main"))
        box = Gtk.Box(halign=Gtk.Align.CENTER)
        box.set_margin_top(20)
        box.pack_start(back, False, False, 0)
        page.pack_start(box, False, False, 0)
        return page

    # -- events --------------------------------------------------------------

    def _on_more_info(self, _button: Gtk.Button) -> None:
        if open_system_settings():
            self.close()
        else:  # no native "About" page on this desktop: show our own details
            if self.stack.get_child_by_name("details") is None:
                self._add_page(self._build_details_page(), "details")
            self.stack.set_visible_child_name("details")

    def _on_press(self, _widget: Gtk.Widget, event: Gdk.EventButton) -> bool:
        if event.button == 1:  # drag the borderless window from anywhere not selectable
            self.begin_move_drag(event.button, int(event.x_root), int(event.y_root), event.time)
        return False

    def _on_key(self, _widget: Gtk.Widget, event: Gdk.EventKey) -> bool:
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        if ctrl and event.keyval in (Gdk.KEY_w, Gdk.KEY_q):
            self.close()
            return True
        if event.keyval == Gdk.KEY_Escape:
            if self.stack.get_visible_child_name() == "details":
                self.stack.set_visible_child_name("main")
            else:
                self.close()
            return True
        return False


class AboutApp(_AppBase):
    def __init__(self, theme: str = "auto", lang: str | None = None):
        # NON_UNIQUE: no D-Bus needed, so it also starts from a bare window-manager session.
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
        self._theme, self._lang = theme, lang
        self._window: AboutWindow | None = None

    def do_activate(self) -> None:  # noqa: N802 - GTK vfunc name
        if self._window is None:
            tr = get_strings(self._lang)
            GLib.set_application_name(tr["win_title"])
            self._window = AboutWindow(self, tr, self._theme)
            # A registered application window keeps the main loop running while hidden.
            self._window.connect("destroy", self._forget_window)
            self._window.load()
        elif self._window.get_visible():
            self._window.present()

    def _forget_window(self, _window):
        self._window = None


def run_gui(theme: str = "auto", lang: str | None = None) -> int:
    # The program name becomes the Wayland app_id / X11 class, so window rules
    # (and the .desktop file) can match it reliably.
    GLib.set_prgname(APP_ID)
    return AboutApp(theme, lang).run([sys.argv[0]])
