"""Embedded illustrations and HiDPI rendering with a themed icon fallback."""
from __future__ import annotations

from .gtk_support import Gdk, GdkPixbuf, GLib, Gtk

ILLUSTRATION_SIZE = (172, 110)
LAPTOP_SVG = """<svg width="172" height="110" viewBox="0 0 172 110" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="wall" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#141e30"/>
      <stop offset="50%" stop-color="#243b55"/>
      <stop offset="100%" stop-color="#4b2c5e"/>
    </linearGradient>
    <linearGradient id="blackBody" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#36363a"/>
      <stop offset="50%" stop-color="#222225"/>
      <stop offset="100%" stop-color="#141416"/>
    </linearGradient>
  </defs>
  <ellipse cx="86" cy="94" rx="76" ry="3.5" fill="#000000" opacity="0.28"/>
  <rect x="28" y="8" width="116" height="76" rx="6" fill="#161618" stroke="#3c3c40" stroke-width="1.5"/>
  <rect x="32" y="12" width="108" height="67" rx="2" fill="url(#wall)"/>
  <rect x="58" y="72.5" width="56" height="4.5" rx="2.2" fill="#ffffff" opacity="0.35"/>
  <path d="M 12 84 L 160 84 L 155 90 Q 153 92 149 92 L 23 92 Q 19 92 17 90 Z" fill="url(#blackBody)" stroke="#323236" stroke-width="0.8"/>
  <path d="M 73 84 L 99 84 L 97 86.5 L 75 86.5 Z" fill="#101012"/>
</svg>
"""

DESKTOP_SVG = """<svg width="172" height="110" viewBox="0 0 172 110" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="wallD" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#141e30"/>
      <stop offset="50%" stop-color="#243b55"/>
      <stop offset="100%" stop-color="#4b2c5e"/>
    </linearGradient>
    <linearGradient id="standGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#2c2c30"/>
      <stop offset="100%" stop-color="#18181b"/>
    </linearGradient>
  </defs>
  <ellipse cx="86" cy="98" rx="42" ry="3" fill="#000000" opacity="0.28"/>
  <rect x="76" y="76" width="20" height="18" fill="url(#standGrad)"/>
  <rect x="60" y="93" width="52" height="4" rx="2" fill="#323236"/>
  <rect x="26" y="6" width="120" height="74" rx="6" fill="#161618" stroke="#3c3c40" stroke-width="1.5"/>
  <rect x="30" y="10" width="112" height="65" rx="2" fill="url(#wallD)"/>
  <rect x="58" y="68" width="56" height="4.5" rx="2.2" fill="#ffffff" opacity="0.35"/>
</svg>
"""


def _render_svg(data: bytes, scale: int) -> GdkPixbuf.Pixbuf:
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(ILLUSTRATION_SIZE[0] * scale, ILLUSTRATION_SIZE[1] * scale)
    loader.write(data)
    loader.close()
    pixbuf = loader.get_pixbuf()
    if pixbuf is None:
        raise ValueError("SVG could not be rendered")
    return pixbuf


def make_illustration(laptop: bool, scale: int) -> Gtk.Image:
    """The device picture, crisp on HiDPI; falls back to a themed icon."""
    try:
        data = (LAPTOP_SVG if laptop else DESKTOP_SVG).encode("utf-8")
        if scale > 1:
            try:
                surface = Gdk.cairo_surface_create_from_pixbuf(
                    _render_svg(data, scale), scale, None
                )
                return Gtk.Image.new_from_surface(surface)
            except Exception:  # noqa: BLE001 - pycairo missing: use the 1x image
                pass
        return Gtk.Image.new_from_pixbuf(_render_svg(data, 1))
    except (GLib.Error, ValueError):  # e.g. librsvg is not installed
        icon = "computer-laptop" if laptop else "computer"
        return Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DIALOG)
