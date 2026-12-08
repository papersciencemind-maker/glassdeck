"""SHELVED – snapshot-based "frosted glass" backdrop (former Translucent mode).

Not imported anywhere.  Kept as a starting point for a future blurred
Transparent material.  How it worked:
  1. in Panel.show_panel(), *before* the window is mapped, grab the screen
     region behind the panel from the root window;
  2. downscale ×4, Gaussian blur, boost saturation ×1.7 (macOS "vibrancy");
  3. in Panel._draw(), paint it inside the rounded clip, then the tint.
Why it was dropped: it is a still photo – anything that changes behind the
panel while it is open (video, scrolling, moving windows) is not updated.

To revive it, wire it back into panel.py like this:

    # show_panel(), after computing x, y and before self.show():
    self.backdrop = capture_backdrop(x + MARGIN, y + MARGIN, PANEL_WIDTH,
                                     min(900, geo.y + geo.height - y - MARGIN), 28)

    # _draw(), right after cr.clip():
    if self.backdrop is not None:
        (surf, _keep), scale = self.backdrop
        cr.save(); cr.translate(x, y); cr.scale(scale, scale)
        cr.set_source_surface(surf, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_BILINEAR)
        cr.get_source().set_extend(cairo.EXTEND_PAD)
        cr.paint(); cr.restore()
"""
import cairo
import gi
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

try:
    from PIL import Image, ImageEnhance, ImageFilter   # apt: python3-pil
except ImportError:
    Image = None


def blur_pixbuf(pixbuf, radius):
    """-> ((cairo.ImageSurface, keepalive_buffer), scale) where
    scale = original size / surface size."""
    pw, ph = pixbuf.get_width(), pixbuf.get_height()
    down = 4
    sw, sh = max(1, pw // down), max(1, ph // down)
    if Image is not None:
        mode = "RGBA" if pixbuf.get_has_alpha() else "RGB"
        img = Image.frombytes(mode, (pw, ph), pixbuf.get_pixels(), "raw", mode,
                              pixbuf.get_rowstride())
        img = img.convert("RGB").resize((sw, sh), Image.BILINEAR)
        img = img.filter(ImageFilter.GaussianBlur(max(1, radius / down)))
        img = ImageEnhance.Color(img).enhance(1.7)
        data = bytearray(img.convert("RGBA").tobytes("raw", "BGRA"))
        surf = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, sw, sh, sw * 4)
        return (surf, data), pw / sw
    # cairo-only fallback: repeated down-sampling approximates a blur
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, pw, ph)
    cr = cairo.Context(surf)
    Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
    cr.paint()
    for _ in range(3):
        small = cairo.ImageSurface(cairo.FORMAT_ARGB32, sw, sh)
        c2 = cairo.Context(small)
        c2.scale(sw / surf.get_width(), sh / surf.get_height())
        c2.set_source_surface(surf, 0, 0)
        c2.get_source().set_filter(cairo.FILTER_GOOD)
        c2.paint()
        surf = small
    return (surf, None), pw / sw


def capture_backdrop(x, y, wd, ht, radius):
    """Grab and blur the screen region (x, y, wd, ht). Call before mapping."""
    root = Gdk.get_default_root_window()
    try:
        pb = Gdk.pixbuf_get_from_window(root, x, y, wd, max(1, ht))
    except Exception:
        return None
    if pb is None:
        return None
    surf, scale = blur_pixbuf(pb, radius)
    return surf, scale * wd / pb.get_width()   # HiDPI: back to logical px
