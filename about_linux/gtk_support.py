"""Optional GTK imports so terminal reports also work on headless Linux."""
GTK_HELP = """\
about-this-linux needs GTK 3 and PyGObject for the window (plus librsvg for the illustration).
  Arch/EndeavourOS : sudo pacman -S python-gobject gtk3 librsvg
  Debian/Ubuntu    : sudo apt install python3-gi gir1.2-gtk-3.0 librsvg2-common
  Fedora           : sudo dnf install python3-gobject gtk3 librsvg2"""

try:
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("GdkPixbuf", "2.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango

    HAVE_GTK = True
except (ImportError, ValueError):  # PyGObject or the GTK typelibs are missing
    Gdk = GdkPixbuf = Gio = GLib = Gtk = Pango = None
    HAVE_GTK = False
