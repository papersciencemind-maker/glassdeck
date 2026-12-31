"""Screenshot with an editor (GlassDeck's take on Flameshot).

The screen is frozen, you drag a rectangle, draw on it (line, arrow, box,
ellipse, pen, highlighter, text, step numbers, pixelate) and copy it, save it or
pin it on the screen.  Shapes can stay separate layers (move, restyle or delete
them afterwards) or be drawn flat like Flameshot does.  Everything is drawn with
cairo, so it needs no icon theme."""
import ctypes
import gc
import colorsys
import copy
import math
import os

import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango, PangoCairo

from . import backends as be
from . import colorpick
from . import strokes
from . import textstyle
from .i18n import tr

colorpick.tr = tr
from .widgets import squircle

PALETTE = (
    ("#ff3b30", "#ff9500", "#ffcc00", "#34c759", "#00c7be", "#0a84ff", "#5e5ce6", "#bf5af2", "#ff2d55"),
    ("#ffffff", "#e5e5ea", "#aeaeb2", "#8e8e93", "#636366", "#3a3a3c", "#1c1c1e", "#000000", "#a2845e"),
)
HANDLE = 6
ACCENT = (0.04, 0.52, 1.0)
_pins = []                  # pinned screenshots stay alive while open
_styled = set()             # the style sheets already given to the screen: once each, not once a capture


def release_on_destroy(window):
    """A closed window must give its pictures back. Its gestures and cards point back at it, so it is never
    freed by itself, and each capture left some 50 MB of screen-sized pictures behind."""
    window.connect("destroy", _destroyed)


def _destroyed(window):
    parts = [window]

    def walk(widget, *_):
        parts.append(widget)
        if isinstance(widget, Gtk.Container):
            widget.forall(walk)

    window.forall(walk)
    # a moment later: what closing still has to do (copy, open the editor) reads from the window
    GLib.timeout_add(800, _release, parts)


def _release(parts):
    for part in parts:
        part.__dict__.clear()
    parts.clear()
    gc.collect()
    trim()
    return False


def trim():
    """Hand freed memory back to the system (glibc keeps it otherwise)."""
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except (OSError, AttributeError):
        pass
STYLED = ("line", "arrow", "rect", "ellipse", "pen")       # take a line style
SQUARE = ("rect", "box", "ellipse", "disc", "pixelate")    # Ctrl keeps them square / round
# what you last chose is kept while GlassDeck runs
STATE = {"color": "#ff3b30", "alpha": 1.0, "size": 5, "layers": True, "hl": "shape", "line": "solid",
         "hint": True, "outline": True, "outline_color": None, "text": None}


def _rgb(hexcolor):
    return tuple(int(hexcolor[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


def _hex(r, g, b):
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


# ------------------------------------------------------------------ icons
def _icon(cr, kind, w, h, fg):
    """Small line icons for the toolbar, drawn with cairo."""
    cr.set_source_rgba(*fg)
    cr.set_line_width(1.8)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cx, cy = w / 2, h / 2
    r = min(w, h) * 0.30
    if kind == "pick":                          # a mouse pointer, centred on its own box
        k = r * 2.2 / 19
        pts = ((0, 0), (0, 16), (4, 12.4), (6.8, 19), (9.6, 17.8), (6.9, 11.4), (12.2, 11.4))
        for i, (px, py) in enumerate(pts):
            X, Y = cx + (px - 6.1) * k, cy + (py - 9.5) * k
            (cr.move_to if i == 0 else cr.line_to)(X, Y)
        cr.close_path()
        cr.stroke()
    elif kind == "arrow":
        cr.move_to(cx - r, cy + r)
        cr.line_to(cx + r, cy - r)
        cr.stroke()
        cr.move_to(cx + r * 0.1, cy - r)
        cr.line_to(cx + r, cy - r)
        cr.line_to(cx + r, cy - r * 0.1)
        cr.stroke()
    elif kind == "select":
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            cr.move_to(cx, cy)
            cr.line_to(cx + dx * r * 1.05, cy + dy * r * 1.05)
            cr.stroke()
            ax, ay = cx + dx * r * 1.05, cy + dy * r * 1.05
            cr.move_to(ax - dx * r * 0.35 + dy * r * 0.35, ay - dy * r * 0.35 + dx * r * 0.35)
            cr.line_to(ax, ay)
            cr.line_to(ax - dx * r * 0.35 - dy * r * 0.35, ay - dy * r * 0.35 - dx * r * 0.35)
            cr.stroke()
    elif kind == "layers":
        for i, off in enumerate((r * 0.55, 0, -r * 0.55)):
            cr.move_to(cx, cy + off - r * 0.55)
            cr.line_to(cx + r, cy + off)
            cr.line_to(cx, cy + off + r * 0.55)
            cr.line_to(cx - r, cy + off)
            cr.close_path()
            cr.stroke()
    elif kind == "line":
        cr.move_to(cx - r, cy + r * 0.8)
        cr.line_to(cx + r, cy - r * 0.8)
        cr.stroke()
    elif kind == "box":
        cr.rectangle(cx - r, cy - r * 0.75, 2 * r, 1.5 * r)
        cr.fill()
    elif kind == "rect":
        cr.rectangle(cx - r, cy - r * 0.75, 2 * r, 1.5 * r)
        cr.stroke()
    elif kind == "ellipse":
        cr.save()
        cr.translate(cx, cy)
        cr.scale(1.0, 0.78)
        cr.arc(0, 0, r, 0, 2 * math.pi)
        cr.restore()
        cr.stroke()
    elif kind == "disc":
        cr.save()
        cr.translate(cx, cy)
        cr.scale(1.0, 0.78)
        cr.arc(0, 0, r, 0, 2 * math.pi)
        cr.restore()
        cr.fill()
    elif kind == "pen":
        cr.move_to(cx - r, cy + r * 0.6)
        cr.curve_to(cx - r * 0.4, cy - r * 1.2, cx + r * 0.1, cy + r * 1.2, cx + r, cy - r * 0.6)
        cr.stroke()
    elif kind == "marker":
        cr.set_line_width(6)
        cr.set_line_cap(cairo.LINE_CAP_BUTT)
        cr.set_source_rgba(fg[0], fg[1], fg[2], fg[3] * 0.55)
        cr.move_to(cx - r, cy + r * 0.3)
        cr.line_to(cx + r, cy - r * 0.3)
        cr.stroke()
    elif kind == "text":
        cr.move_to(cx - r * 0.8, cy - r * 0.8)
        cr.line_to(cx + r * 0.8, cy - r * 0.8)
        cr.move_to(cx, cy - r * 0.8)
        cr.line_to(cx, cy + r * 0.9)
        cr.stroke()
    elif kind == "number":
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.stroke()
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(r * 1.25)
        ext = cr.text_extents("1")
        cr.move_to(cx - ext.width / 2 - ext.x_bearing, cy + ext.height / 2)
        cr.show_text("1")
    elif kind == "pixelate":
        s = r * 0.62
        for i in range(-1, 1):
            for j in range(-1, 1):
                if (i + j) % 2 == 0:
                    cr.rectangle(cx + i * s, cy + j * s, s, s)
        cr.fill()
        cr.rectangle(cx - s, cy - s, 2 * s, 2 * s)
        cr.stroke()
    elif kind == "undo":
        cr.arc(cx, cy + r * 0.1, r * 0.85, math.pi * 1.1, math.pi * 2.1)
        cr.stroke()
        cr.move_to(cx - r * 1.0, cy - r * 0.5)
        cr.line_to(cx - r * 0.85, cy + r * 0.15)
        cr.line_to(cx - r * 0.2, cy - r * 0.2)
        cr.stroke()
    elif kind == "redo":
        cr.save()
        cr.translate(w, 0)
        cr.scale(-1, 1)
        _icon(cr, "undo", w, h, fg)
        cr.restore()
    elif kind == "copy":
        cr.rectangle(cx - r * 0.2, cy - r * 0.9, r * 1.1, r * 1.3)
        cr.stroke()
        cr.rectangle(cx - r * 0.9, cy - r * 0.3, r * 1.1, r * 1.3)
        cr.stroke()
    elif kind == "save":
        cr.move_to(cx, cy - r)
        cr.line_to(cx, cy + r * 0.35)
        cr.move_to(cx - r * 0.55, cy - r * 0.2)
        cr.line_to(cx, cy + r * 0.4)
        cr.line_to(cx + r * 0.55, cy - r * 0.2)
        cr.move_to(cx - r, cy + r * 0.9)
        cr.line_to(cx + r, cy + r * 0.9)
        cr.stroke()
    elif kind == "pin":
        cr.arc(cx, cy - r * 0.25, r * 0.55, 0, 2 * math.pi)
        cr.fill()
        cr.move_to(cx, cy + r * 0.2)
        cr.line_to(cx, cy + r)
        cr.stroke()
    elif kind == "round":
        squircle(cr, cx - r * 1.1, cy - r * 1.1, r * 2.2, r * 2.2, r * 0.9)
        cr.stroke()
    elif kind == "editor":
        cr.rectangle(cx - r, cy - r, r * 2, r * 2)
        cr.stroke()
        cr.move_to(cx - r * 0.45, cy + r * 0.45)
        cr.line_to(cx + r * 0.6, cy - r * 0.6)
        cr.stroke()
    elif kind == "help":
        cr.arc(cx, cy, r * 1.15, 0, 2 * math.pi)
        cr.stroke()
        cr.arc(cx, cy - r * 0.32, r * 0.42, math.pi * 1.05, math.pi * 2.35)
        cr.line_to(cx, cy + r * 0.28)
        cr.stroke()
        cr.arc(cx, cy + r * 0.62, 0.9, 0, 2 * math.pi)
        cr.fill()
    elif kind in ("bold", "italic", "under"):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription({"bold": "Serif Bold 13", "italic": "Serif Italic 13"}.get(
            kind, "Serif 13")))
        lay.set_text({"bold": "B", "italic": "I"}.get(kind, "U"), -1)
        tw, th = lay.get_pixel_size()
        cr.move_to(cx - tw / 2, cy - th / 2 - (1 if kind == "under" else 0))
        PangoCairo.show_layout(cr, lay)
        if kind == "under":
            cr.set_line_width(1.4)
            cr.move_to(cx - 6, cy + 9)
            cr.line_to(cx + 6, cy + 9)
            cr.stroke()
    elif kind in ("left", "center", "right"):
        for i, wide in enumerate((18, 11, 18, 11)):
            x = cx - 9 + (18 - wide) * {"left": 0, "center": 0.5, "right": 1}[kind]
            cr.move_to(x, cy - 7.5 + i * 5)
            cr.line_to(x + wide, cy - 7.5 + i * 5)
        cr.stroke()
    elif kind == "close":
        cr.move_to(cx - r * 0.8, cy - r * 0.8)
        cr.line_to(cx + r * 0.8, cy + r * 0.8)
        cr.move_to(cx + r * 0.8, cy - r * 0.8)
        cr.line_to(cx - r * 0.8, cy + r * 0.8)
        cr.stroke()




# ---------------------------------------------------------------- widgets
class Glass(Gtk.Box):
    """A floating card of frosted glass: the blurred screen behind it, darkened,
    with a light rim and a soft shadow."""
    PAD = 12

    def __init__(self, win, orientation=Gtk.Orientation.HORIZONTAL, spacing=0, radius=16, matte=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win, self.radius, self.matte = win, radius, matte
        self.inner = Gtk.Box(orientation=orientation, spacing=spacing)
        for side in ("top", "bottom", "start", "end"):
            getattr(self.inner, "set_margin_" + side)(self.PAD + 6)
        Gtk.Box.pack_start(self, self.inner, True, True, 0)
        self.connect("draw", self._draw)

    def pack_start(self, child, expand=True, fill=True, padding=0):
        self.inner.pack_start(child, expand, fill, padding)

    def _shadow(self, w, h):
        key = (w, h)
        if getattr(self, "_sh_key", None) != key:
            p, r = self.PAD, self.radius
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
            c = cairo.Context(surf)
            for i in range(p, 0, -2):
                squircle(c, p - i * 0.7, p - i * 0.4 + 4, w - 2 * p + i * 1.4, h - 2 * p + i * 1.0, r + i * 0.7)
                c.set_source_rgba(0, 0, 0, 0.022 * (1 - i / p) ** 1.2 * 3)
                c.fill()
            self._sh_key, self._sh = key, surf
        return self._sh

    def _draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        p, r = self.PAD, self.radius
        cr.set_source_surface(self._shadow(w, h), 0, 0)
        cr.paint()
        cr.save()
        squircle(cr, p, p, w - 2 * p, h - 2 * p, r)
        cr.clip_preserve()
        if self.matte:                          # a plain, solid panel
            cr.set_source_rgb(28 / 255, 28 / 255, 33 / 255)
            cr.paint()
        else:
            try:
                x, y = self.translate_coordinates(self.win.fixed, 0, 0)
            except TypeError:
                x = y = 0
            cr.set_source_surface(self.win.blurred(), -x, -y)
            cr.paint()
            cr.set_source_rgba(14 / 255, 14 / 255, 20 / 255, 0.80)
            cr.paint()
        grad = cairo.LinearGradient(0, p, 0, h - p)
        grad.add_color_stop_rgba(0, 1, 1, 1, 0.13)
        grad.add_color_stop_rgba(0.5, 1, 1, 1, 0.0)
        cr.set_source(grad)
        cr.paint()
        cr.restore()
        squircle(cr, p + 0.5, p + 0.5, w - 2 * p - 1, h - 2 * p - 1, r)
        cr.set_source_rgba(1, 1, 1, 0.22)
        cr.set_line_width(1)
        cr.stroke()
        return False


class IconButton(Gtk.Button):
    def __init__(self, kind, tip, on_click):
        super().__init__()
        self.get_style_context().add_class("snip-btn")
        self.kind, self.active = kind, False
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.set_can_focus(False)
        self.set_size_request(38, 36)
        self.set_tooltip_text(tip)
        self.connect("draw", self._draw)
        self.connect("clicked", lambda *_: on_click(kind))

    def set_active(self, on):
        self.active = on
        self.queue_draw()

    def _draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        flags = self.get_state_flags()
        if self.active:
            squircle(cr, 2, 2, w - 4, h - 4, 11)
            g = cairo.LinearGradient(0, 0, 0, h)
            g.add_color_stop_rgba(0, 0.25, 0.62, 1.0, 1)
            g.add_color_stop_rgba(1, 0.04, 0.45, 0.95, 1)
            cr.set_source(g)
            cr.fill()
        elif flags & Gtk.StateFlags.ACTIVE:
            squircle(cr, 2, 2, w - 4, h - 4, 11)
            cr.set_source_rgba(1, 1, 1, 0.26)
            cr.fill()
        elif flags & Gtk.StateFlags.PRELIGHT:
            squircle(cr, 2, 2, w - 4, h - 4, 11)
            cr.set_source_rgba(1, 1, 1, 0.14)
            cr.fill()
        _icon(cr, self.kind, w, h, (1, 1, 1, 1))
        return True


class Swatch(Gtk.Button):
    def __init__(self, value, on_click, rainbow=False):
        super().__init__()
        self.get_style_context().add_class("snip-btn")
        self.value, self.rainbow, self.active = value, rainbow, False
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.set_can_focus(False)
        self.set_size_request(24, 24)
        self.connect("draw", self._draw)
        self.connect("clicked", lambda *_: on_click(value))

    def set_active(self, on):
        self.active = on
        self.queue_draw()

    def _draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        cx, cy, r = w / 2, h / 2, 8.5
        if self.rainbow:
            for i in range(24):
                a0, a1 = i * math.pi / 12, (i + 1) * math.pi / 12 + 0.02
                cr.move_to(cx, cy)
                cr.arc(cx, cy, r, a0, a1)
                cr.close_path()
                cr.set_source_rgb(*colorsys.hsv_to_rgb(i / 24, 0.85, 1))
                cr.fill()
            cr.arc(cx, cy, r * 0.42, 0, 2 * math.pi)
            cr.set_source_rgb(0.12, 0.12, 0.14)
            cr.fill()
        else:
            cr.arc(cx, cy, r, 0, 2 * math.pi)
            cr.set_source_rgb(*_rgb(self.value))
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, 0.35)
            cr.set_line_width(1)
            cr.stroke()
        if self.active:
            cr.arc(cx, cy, r + 3, 0, 2 * math.pi)
            cr.set_source_rgba(1, 1, 1, 0.95)
            cr.set_line_width(2)
            cr.stroke()
        elif self.get_state_flags() & Gtk.StateFlags.PRELIGHT:
            cr.arc(cx, cy, r + 3, 0, 2 * math.pi)
            cr.set_source_rgba(1, 1, 1, 0.4)
            cr.set_line_width(1.5)
            cr.stroke()
        return True


class Chip(Gtk.Button):
    """A pill with a label that can be switched on."""

    def __init__(self, text, tip, on_click, icon="layers"):
        super().__init__()
        self.get_style_context().add_class("snip-btn")
        self.text, self.active, self.icon = text, False, icon
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.set_can_focus(False)
        self.set_tooltip_text(tip)
        self.set_size_request(-1, 28)
        self.connect("draw", self._draw)
        self.connect("clicked", lambda *_: on_click())

    def set_active(self, on):
        self.active = on
        self.queue_draw()

    def do_get_preferred_width(self):
        return 120, 150

    def _draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        squircle(cr, 1, 1, w - 2, h - 2, 10)
        if self.active:
            cr.set_source_rgba(*ACCENT, 0.95)
        else:
            cr.set_source_rgba(1, 1, 1, 0.14 if not self.get_state_flags() & Gtk.StateFlags.PRELIGHT else 0.22)
        cr.fill()
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Sans 9"))
        lay.set_text(self.text, -1)
        tw, th = lay.get_pixel_size()
        _icon(cr, self.icon, 26, h, (1, 1, 1, 1))
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(26 + (w - 26 - tw) / 2, (h - th) / 2)
        PangoCairo.show_layout(cr, lay)
        return True


class Toggle(Gtk.Button):
    """A row with a label and a sliding on/off switch, like the ones in the panel."""

    def __init__(self, text, tip, on_click, icon=None):
        super().__init__()
        self.get_style_context().add_class("snip-btn")
        self.text, self.active, self.pos = text, False, 0.0
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.set_can_focus(False)
        self.set_tooltip_text(tip)
        self.set_size_request(-1, 30)
        self.connect("draw", self._draw)
        self.connect("clicked", lambda *_: on_click())

    def set_active(self, on):
        if on == self.active:
            return
        self.active = on
        if not self.get_mapped():
            self.pos = 1.0 if on else 0.0
            self.queue_draw()
            return
        GLib.timeout_add(16, self._step)

    def _step(self):
        goal = 1.0 if self.active else 0.0
        self.pos += max(-0.2, min(0.2, goal - self.pos))
        self.queue_draw()
        return abs(goal - self.pos) > 1e-3

    def _draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Sans 10"))
        lay.set_text(self.text, -1)
        th = lay.get_pixel_size()[1]
        cr.set_source_rgba(1, 1, 1, 0.9)
        cr.move_to(2, (h - th) / 2)
        PangoCairo.show_layout(cr, lay)
        tw, tk = 40, 22
        x, y = w - tw - 2, (h - tk) / 2
        t = self.pos
        cr.new_sub_path()                           # a true pill, not a squircle
        cr.arc(x + tk / 2, y + tk / 2, tk / 2, math.pi / 2, 3 * math.pi / 2)
        cr.arc(x + tw - tk / 2, y + tk / 2, tk / 2, -math.pi / 2, math.pi / 2)
        cr.close_path()
        cr.set_source_rgba(ACCENT[0] * t + 1 * (1 - t) * 0.5, ACCENT[1] * t + 0.5 * (1 - t),
                           ACCENT[2] * t + 0.5 * (1 - t), 0.95 * t + 0.35 * (1 - t))
        cr.fill()
        cr.arc(x + tk / 2 + (tw - tk) * t, y + tk / 2, tk / 2 - 2, 0, 2 * math.pi)
        cr.set_source_rgb(1, 1, 1)
        cr.fill()
        return True


class Slider(Gtk.DrawingArea):
    """A drawn slider with a value label, in glass style."""

    def __init__(self, lo, hi, value, fmt, on_change, on_press=None):
        super().__init__()
        self.lo, self.hi, self.value, self.fmt = lo, hi, value, fmt
        self.on_change, self.on_press = on_change, on_press
        self.set_size_request(224, 26)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK)
        self.drag = False
        self.connect("scroll-event", self._wheel)
        self.connect("draw", self._draw)
        self.connect("button-press-event", self._press)
        self.connect("button-release-event", lambda *_: setattr(self, "drag", False) or True)
        self.connect("motion-notify-event", self._move)

    TRACK = (8, 168)       # x range of the track

    def _wheel(self, _w, ev):
        """The mouse wheel over a slider moves it."""
        d = {Gdk.ScrollDirection.UP: 1, Gdk.ScrollDirection.DOWN: -1}.get(ev.direction, 0)
        if not d:
            return False
        span = self.hi - self.lo
        step = max(1.0, span / 50) if span >= 10 else span / 20
        if self.on_press:
            self.on_press()
        self.value = min(max(self.value + d * step, self.lo), self.hi)
        self.on_change(self.value)
        self.queue_draw()
        return True

    def set_value(self, v):
        self.value = min(max(v, self.lo), self.hi)
        self.queue_draw()

    def _from_x(self, x):
        a, b = self.TRACK
        t = min(max((x - a) / (b - a), 0), 1)
        return self.lo + t * (self.hi - self.lo)

    def _press(self, _w, ev):
        if ev.button != 1:
            return False
        self.drag = True
        if self.on_press:
            self.on_press()
        self._move(None, ev)
        return True

    def _move(self, _w, ev):
        if self.drag:
            self.value = self._from_x(ev.x)
            self.on_change(self.value)
            self.queue_draw()
        return True

    def _draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        a, b = self.TRACK
        t = (self.value - self.lo) / (self.hi - self.lo)
        x = a + t * (b - a)
        cy = h / 2
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(4)
        cr.set_source_rgba(1, 1, 1, 0.2)
        cr.move_to(a, cy)
        cr.line_to(b, cy)
        cr.stroke()
        cr.set_source_rgba(*ACCENT, 1)
        cr.move_to(a, cy)
        cr.line_to(x, cy)
        cr.stroke()
        cr.arc(x, cy + 1, 8, 0, 2 * math.pi)
        cr.set_source_rgba(0, 0, 0, 0.35)
        cr.fill()
        cr.arc(x, cy, 8, 0, 2 * math.pi)
        cr.set_source_rgb(1, 1, 1)
        cr.fill()
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Sans Bold 9"))
        lay.set_text(self.fmt(self.value), -1)
        tw, th = lay.get_pixel_size()
        cr.set_source_rgba(1, 1, 1, 0.95)
        cr.move_to(w - tw - 2, (h - th) / 2)
        PangoCairo.show_layout(cr, lay)
        return True


class _Step(Gtk.Button):
    """The - and + beside the text size."""

    def __init__(self, sign, tip, on_click):
        super().__init__()
        self.get_style_context().add_class("snip-btn")
        self.sign = sign
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.set_can_focus(False)
        self.set_size_request(22, 28)
        self.set_tooltip_text(tip)
        self.connect("draw", self._draw)
        self.connect("clicked", lambda *_: on_click(sign))

    def _draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        squircle(cr, 0, 2, w, h - 4, 8)
        cr.set_source_rgba(1, 1, 1, 0.24 if self.get_state_flags() & Gtk.StateFlags.PRELIGHT else 0.13)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.set_line_width(1.8)
        cr.move_to(w / 2 - 4, h / 2)
        cr.line_to(w / 2 + 4, h / 2)
        if self.sign > 0:
            cr.move_to(w / 2, h / 2 - 4)
            cr.line_to(w / 2, h / 2 + 4)
        cr.stroke()
        return True


class _SizeSlider(Slider):
    def _wheel(self, _w, ev):
        d = {Gdk.ScrollDirection.UP: 1, Gdk.ScrollDirection.DOWN: -1}.get(ev.direction, 0)
        if d:
            self.step(d)
        return bool(d)


class TextSize(Gtk.Box):
    """The size of a text: a slider, - and +, and a box to type it in. on_done(): the keyboard is free again."""

    def __init__(self, value, on_change, on_begin, on_done):
        super().__init__(spacing=5)
        self.value, self.on_change, self.on_begin, self.on_done = value, on_change, on_begin, on_done
        self.quiet = self.typed = self.begun = False
        # the same way along the slider makes a text the same times larger, wherever it is
        self.slider = _SizeSlider(math.log(textstyle.SMALL), math.log(textstyle.LARGE), math.log(value), lambda _v: "",
                                  lambda v: self._use(math.exp(v)), on_begin)
        self.slider.TRACK = (8, 134)
        self.slider.set_size_request(144, 28)
        self.slider.step = self.step
        self.pack_start(self.slider, False, False, 0)
        self.pack_start(_Step(-1, tr("Smaller"), self.step), False, False, 0)
        self.box = Gtk.Entry()
        self.box.get_style_context().add_class("cp-entry")
        self.box.get_style_context().add_class("text-size")
        self.box.set_width_chars(3)
        self.box.set_max_width_chars(3)
        self.box.set_max_length(3)
        self.box.set_alignment(0.5)
        self.box.set_tooltip_text(tr("Text size"))
        colorpick.shy(self.box)
        self.box.connect("changed", self._typing)
        self.box.connect("activate", self._typed)
        self.box.connect("focus-out-event", self._left)
        self.box.connect("key-press-event", self._key)
        self.pack_start(self.box, True, True, 0)
        self.pack_start(_Step(1, tr("Larger"), self.step), False, False, 0)
        self.set_value(value)

    def set_value(self, value):
        self.value = value
        self.slider.set_value(math.log(value))
        if not self.typed:
            self.quiet = True
            self.box.set_text(str(value))
            self.quiet = False

    def _use(self, value):
        value = textstyle.limit(value)
        if value != self.value:
            self.set_value(value)
            self.on_change(value)

    def step(self, d):
        self.on_begin()
        self.typed = False
        self._use(textstyle.step(self.value, d))

    def _typing(self, *_):
        text = self.box.get_text().strip()
        if self.quiet or not text.isdecimal() or not textstyle.SMALL <= int(text) <= textstyle.LARGE:
            self.typed = self.typed or not self.quiet
            return
        self.typed = True
        if int(text) != self.value:
            if not self.begun:                  # one step to undo, however many digits
                self.on_begin()
            self.begun = True
            self._use(int(text))

    def _left(self, *_):
        text = self.box.get_text().strip()
        typed, self.typed, self.begun = self.typed, False, False
        if typed and text.isdecimal() and textstyle.limit(int(text)) != self.value:     # too large or too small
            self.on_begin()
            self._use(int(text))
        self.set_value(self.value)
        return False

    def _typed(self, *_):
        self._left()
        self.on_done()

    def _key(self, _w, ev):
        d = {Gdk.KEY_Up: 1, Gdk.KEY_Down: -1}.get(ev.keyval)
        if d:
            self.step(d)
            return True
        if ev.keyval == Gdk.KEY_Escape:
            self._typed()
            return True
        return False


class FontButton(Gtk.Button):
    """The font in use, written in itself; opens the list."""

    def __init__(self, family, on_click):
        super().__init__()
        self.get_style_context().add_class("snip-btn")
        self.family = family
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.set_can_focus(False)
        self.set_size_request(224, 32)
        self.set_tooltip_text(tr("Font"))
        self.connect("draw", self._draw)
        self.connect("clicked", lambda *_: on_click())

    def show_font(self, family):
        self.family = family
        self.queue_draw()

    def _draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        squircle(cr, 2, 1, w - 4, h - 2, 9)
        cr.set_source_rgba(1, 1, 1, 0.22 if self.get_state_flags() & Gtk.StateFlags.PRELIGHT else 0.13)
        cr.fill()
        lay = PangoCairo.create_layout(cr)
        fd = Pango.FontDescription("Sans 11")
        if (self.family, False) not in textstyle.fonts():       # a font of symbols cannot write its own name
            fd.set_family(self.family)
        lay.set_font_description(fd)
        lay.set_width((w - 46) * Pango.SCALE)
        lay.set_ellipsize(Pango.EllipsizeMode.END)
        lay.set_text(self.family, -1)
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(12, (h - lay.get_pixel_size()[1]) / 2)
        PangoCairo.show_layout(cr, lay)
        cr.set_line_width(1.8)
        cr.move_to(w - 20, h / 2 - 2)
        cr.line_to(w - 15, h / 2 + 3)
        cr.line_to(w - 10, h / 2 - 2)
        cr.stroke()
        return True


class Tips(Glass):
    """On-screen help: bigger text, can be moved, closed (F1 or the help button brings it back)."""

    def __init__(self, win):
        super().__init__(win, spacing=10, radius=16)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.l1, self.l2 = Gtk.Label(xalign=0), Gtk.Label(xalign=0)
        for l, cls in ((self.l1, "snip-tip1"), (self.l2, "snip-tip2")):
            l.get_style_context().add_class(cls)
            l.set_line_wrap(True)
            l.set_width_chars(64)
            l.set_max_width_chars(110)
            l.set_size_request(min(900, win.W - 160), -1)
            box.pack_start(l, False, False, 0)
        self.pack_start(box, False, False, 0)
        close = IconButton("close", tr("Hide tips") + "  F1", lambda _k: win._toggle_hint())
        close.set_valign(Gtk.Align.START)
        self.pack_start(close, False, False, 0)


def item_name(it):
    k = it["kind"]
    if k == "text":
        return '"%s"' % it["text"].replace("\n", " ")[:16]
    if k == "number":
        return "%s %d" % (tr("Step number"), it["n"])
    if k == "marker":
        return "%s · %s" % (tr("Highlighter"), tr("Shape") if it.get("mode") == "shape" else tr("Brush"))
    return {"line": tr("Line"), "arrow": tr("Arrow"), "rect": tr("Rectangle"), "box": tr("Filled box"),
            "ellipse": tr("Ellipse"), "disc": tr("Filled ellipse"), "pen": tr("Pen"),
            "pixelate": tr("Pixelate")}.get(k, k)


class Segment(Gtk.DrawingArea):
    """Two or more choices side by side."""

    def __init__(self, opts, value, on_change):
        super().__init__()
        self.opts, self.value, self.on_change = opts, value, on_change
        self.set_size_request(224, 30)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("draw", self._draw)
        self.connect("button-press-event", self._press)

    def set_value(self, v):
        self.value = v
        self.queue_draw()

    def _press(self, _w, ev):
        w = self.get_allocated_width() - 12
        i = int(min(max((ev.x - 6) / (w / len(self.opts)), 0), len(self.opts) - 1))
        self.value = self.opts[i][0]
        self.on_change(self.value)
        self.queue_draw()
        return True

    def _draw(self, _w, cr):
        w, h = self.get_allocated_width() - 12, self.get_allocated_height()
        cr.translate(6, 0)
        squircle(cr, 0, 1, w, h - 2, 10)
        cr.set_source_rgba(1, 1, 1, 0.12)
        cr.fill()
        n = len(self.opts)
        for i, (val, label) in enumerate(self.opts):
            x0 = i * w / n
            if val == self.value:
                squircle(cr, x0 + 2, 3, w / n - 4, h - 6, 8)
                cr.set_source_rgba(*ACCENT, 0.95)
                cr.fill()
            lay = PangoCairo.create_layout(cr)
            lay.set_font_description(Pango.FontDescription("Sans Bold 9"))
            lay.set_text(label, -1)
            tw, th = lay.get_pixel_size()
            cr.set_source_rgb(1, 1, 1)
            cr.move_to(x0 + (w / n - tw) / 2, (h - th) / 2)
            PangoCairo.show_layout(cr, lay)
        return True


def style_name(style):
    return {"solid": tr("Solid line"), "dash": tr("Dashed"), "dot": tr("Dotted"), "dashdot": tr("Dash-dot"),
            "heart": tr("Hearts"), "flower": tr("Flowers"), "star": tr("Stars"), "sparkle": tr("Sparkles"),
            "diamond": tr("Diamonds"), "leaf": tr("Leaves"), "paw": tr("Paws"),
            "note": tr("Music notes")}[style]


class StyleButton(Gtk.Button):
    """One line style in the picker, or (wide) the one in use."""

    def __init__(self, value, on_click, wide=False):
        super().__init__()
        self.get_style_context().add_class("snip-btn")
        self.value, self.wide, self.active = value, wide, False
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.set_can_focus(False)
        self.set_size_request(224 if wide else 37, 30)
        self.set_tooltip_text(tr("Line style") if wide else style_name(value))
        self.connect("draw", self._draw)
        self.connect("clicked", lambda *_: on_click(self.value))

    def show_style(self, value, active=False):
        self.value, self.active = value, active
        self.queue_draw()

    def _draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        squircle(cr, 2, 2, w - 4, h - 4, 9)
        if self.active:
            cr.set_source_rgba(*ACCENT, 0.95)
        else:
            hover = self.get_state_flags() & Gtk.StateFlags.PRELIGHT
            cr.set_source_rgba(1, 1, 1, 0.22 if hover else 0.11)
        cr.fill()
        white = (1.0, 1.0, 1.0)
        if self.value in strokes.STAMPS and not self.wide:
            strokes.stamp(cr, self.value, w / 2, h / 2, 9, white)
            return True
        cr.set_source_rgb(*white)
        left, right = (14, w - 30) if self.wide else (8, w - 8)
        cr.move_to(left, h / 2)
        cr.line_to(right, h / 2)
        strokes.stroke(cr, self.value, 3 if self.value in strokes.DASHES else 3.2, white)
        if self.wide:                               # opens a list
            cr.set_line_width(1.8)
            cr.move_to(w - 20, h / 2 - 2)
            cr.line_to(w - 15, h / 2 + 3)
            cr.line_to(w - 10, h / 2 - 2)
            cr.stroke()
        return True


class LayerList(Gtk.DrawingArea):
    """The shapes, front first: eye, name, raise / lower, delete."""
    ROW, MAXR = 28, 5

    def __init__(self, win):
        super().__init__()
        self.win, self.off, self.n = win, 0, -1
        self.set_size_request(224, self.ROW)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK)
        self.connect("draw", self._draw)
        self.connect("button-press-event", self._press)
        self.connect("scroll-event", self._scroll)

    def rows(self):
        return list(reversed(self.win.items))

    def refresh(self):
        w = self.win
        n = len(w.items)
        sig = (n, id(w.sel_item), tuple((id(i), bool(i.get("hidden")), i["color"]) for i in w.items))
        if n != self.n:
            self.n = n
            self.set_size_request(224, min(max(n, 1), self.MAXR) * self.ROW)
            GLib.idle_add(w._place_toolbar)
        if sig != getattr(self, "sig", None):
            self.sig = sig
            self.queue_draw()

    def _scroll(self, _w, ev):
        d = 1 if ev.direction == Gdk.ScrollDirection.DOWN else -1
        self.off = min(max(self.off + d, 0), max(0, len(self.win.items) - self.MAXR))
        self.queue_draw()
        return True

    def _press(self, _w, ev):
        rows = self.rows()
        i = int(ev.y // self.ROW) + self.off
        if ev.button != 1 or i >= len(rows):
            return True
        it, x = rows[i], ev.x
        if x < 30:
            self.win._layer_toggle(it)
        elif it is self.win.sel_item and 150 <= x < 174:
            self.win._layer_move(it, 1)
        elif it is self.win.sel_item and 174 <= x < 198:
            self.win._layer_move(it, -1)
        elif x >= 198:
            self.win._layer_delete(it)
        else:
            self.win._layer_select(it)
        self.queue_draw()
        return True

    def _draw(self, _w, cr):
        w = self.get_allocated_width()
        rows = self.rows()
        if not rows:
            lay = PangoCairo.create_layout(cr)
            lay.set_font_description(Pango.FontDescription("Sans 9"))
            lay.set_text(tr("No shapes yet"), -1)
            cr.set_source_rgba(1, 1, 1, 0.5)
            cr.move_to(8, 6)
            PangoCairo.show_layout(cr, lay)
            return True
        for r, it in enumerate(rows[self.off:self.off + self.MAXR]):
            y = r * self.ROW
            on = it is self.win.sel_item
            hidden = bool(it.get("hidden"))
            if on:
                squircle(cr, 2, y + 1, w - 4, self.ROW - 2, 8)
                cr.set_source_rgba(*ACCENT, 0.42)
                cr.fill()
            cr.save()                                   # eye
            cr.translate(16, y + self.ROW / 2)
            cr.set_source_rgba(1, 1, 1, 0.4 if hidden else 0.95)
            cr.set_line_width(1.5)
            cr.save()
            cr.scale(1, 0.6)
            cr.arc(0, 0, 7, 0, 2 * math.pi)
            cr.restore()
            cr.stroke()
            if hidden:
                cr.move_to(-7, 6)
                cr.line_to(7, -6)
                cr.stroke()
            else:
                cr.arc(0, 0, 2.3, 0, 2 * math.pi)
                cr.fill()
            cr.restore()
            cr.save()                                   # kind icon with the shape's colour dot
            cr.translate(32, y + 2)
            _icon(cr, it["kind"], 24, 24, (1, 1, 1, 0.4 if hidden else 1))
            cr.restore()
            cr.arc(54, y + 20, 3.5, 0, 2 * math.pi)
            cr.set_source_rgb(*_rgb(it["color"]))
            cr.fill()
            lay = PangoCairo.create_layout(cr)
            lay.set_font_description(Pango.FontDescription("Sans 9"))
            lay.set_ellipsize(Pango.EllipsizeMode.END)
            lay.set_width(84 * Pango.SCALE if on else 140 * Pango.SCALE)
            lay.set_text(item_name(it), -1)
            tw, th = lay.get_pixel_size()
            cr.set_source_rgba(1, 1, 1, 0.4 if hidden else 0.95)
            cr.move_to(62, y + (self.ROW - th) / 2)
            PangoCairo.show_layout(cr, lay)
            if on:                                      # raise, lower
                cr.set_source_rgba(1, 1, 1, 0.95)
                cr.set_line_width(1.8)
                for bx, up in ((162, True), (186, False)):
                    cy = y + self.ROW / 2
                    d = -1 if up else 1
                    cr.move_to(bx - 5, cy - d * 2)
                    cr.line_to(bx, cy + d * 3)
                    cr.line_to(bx + 5, cy - d * 2)
                    cr.stroke()
            cr.set_source_rgba(1, 1, 1, 0.75)           # delete
            cr.set_line_width(1.6)
            cx, cy = w - 14, y + self.ROW / 2
            for sx in (1, -1):
                cr.move_to(cx - 4, cy - 4 * sx)
                cr.line_to(cx + 4, cy + 4 * sx)
            cr.stroke()
        return True


# ------------------------------------------------------------- the editor
def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else min(max(((px - ax) * dx + (py - ay) * dy) / L, 0), 1)
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


TOOLS = ("select", "pick", "line", "arrow", "rect", "box", "ellipse", "disc", "pen", "marker",
         "text", "number", "pixelate")
_scratch = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 8, 8))


def _text_layout(cr, it):
    lay = PangoCairo.create_layout(cr)
    lay.set_font_description(textstyle.description(it))
    lay.set_alignment(textstyle.ALIGN[it.get("align", "left")][0])
    if len(it["pts"]) >= 2:                     # a box that was dragged: the text wraps inside it
        lay.set_width(int(max(20, abs(it["pts"][1][0] - it["pts"][0][0])) * Pango.SCALE))
        lay.set_wrap(Pango.WrapMode.WORD_CHAR)
    text, pre = it["text"], it.get("_pre")
    if pre:                                     # letters still being composed by the input method
        at = min(it.get("_at", len(text)), len(text))
        text = text[:at] + pre + text[at:]
    lay.set_markup(textstyle.markup(it, text), -1)
    return lay


_keeping = []


def _keep_text_style(cfg):
    """Write the text style down for the next start, once it has settled."""
    def write():
        _keeping.clear()
        cfg.set("snip_text", dict(STATE["text"]))
        return False
    if cfg is not None:
        if _keeping:
            GLib.source_remove(_keeping.pop())
        _keeping.append(GLib.timeout_add(700, write))


def _text_origin(it):
    return min(p[0] for p in it["pts"]), min(p[1] for p in it["pts"])


def _outline_rgb(it):
    """The edge colour of a text: the chosen one, else black (white for dark text)."""
    if it.get("outline_color"):
        return _rgb(it["outline_color"])
    r, g, b = _rgb(it["color"])
    return (1, 1, 1) if 0.299 * r + 0.587 * g + 0.114 * b < 0.25 else (0, 0, 0)


def _stroke_w(it):
    return it["size"]


def _stamped(it):
    return it["kind"] in STYLED and it.get("style") in strokes.STAMPS


def bbox(it):
    k, pts = it["kind"], it["pts"]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    pad = it["size"] / 2 + 2
    if k == "number":
        rad = 8 + it["size"] * 1.3
        return pts[0][0] - rad, pts[0][1] - rad, pts[0][0] + rad, pts[0][1] + rad
    if k == "text":
        tw, th = _text_layout(_scratch, it).get_pixel_size()
        ox, oy = _text_origin(it)
        if len(pts) >= 2:
            return ox, oy, ox + abs(pts[1][0] - pts[0][0]), oy + max(th, abs(pts[1][1] - pts[0][1]))
        return ox, oy, ox + max(tw, 6), oy + th
    if k == "marker":
        pad = 2 if it.get("mode") == "shape" else it["size"] * 3.5 / 2 + 2
    if k == "arrow":
        pad = 8 + it["size"] * 2.5
    if _stamped(it):
        pad = max(pad, strokes.stamp_size(it["size"]) / 2 + 2)
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def hit_item(it, x, y):
    k, pts = it["kind"], it["pts"]
    x0, y0, x1, y1 = bbox(it)
    if not (x0 - 4 <= x <= x1 + 4 and y0 - 4 <= y <= y1 + 4):
        return False
    tol = max(7, it["size"] / 2 + 5)
    if _stamped(it):
        tol = max(tol, strokes.stamp_size(it["size"]) / 2 + 3)
    if k in ("line", "arrow") and len(pts) >= 2:
        return _seg_dist(x, y, *pts[0], *pts[-1]) <= tol
    if k in ("pen", "marker") and len(pts) >= 2 and not (k == "marker" and it.get("mode") == "shape"):
        if k == "marker":
            tol = it["size"] * 3.5 / 2 + 5
        return any(_seg_dist(x, y, *pts[i], *pts[i + 1]) <= tol for i in range(len(pts) - 1))
    if k == "rect" and len(pts) >= 2:
        (ax, ay), (bx, by) = pts[0], pts[-1]
        l, r, t, b = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
        inside = l - tol <= x <= r + tol and t - tol <= y <= b + tol
        deep = l + tol < x < r - tol and t + tol < y < b - tol
        return inside and not deep
    if k in ("ellipse", "disc") and len(pts) >= 2:
        (ax, ay), (bx, by) = pts[0], pts[-1]
        rx, ry = max(abs(bx - ax) / 2, 1), max(abs(by - ay) / 2, 1)
        n = math.hypot((x - (ax + bx) / 2) / rx, (y - (ay + by) / 2) / ry)
        edge = abs(n - 1) * min(rx, ry) <= tol
        return edge or (k == "disc" and n < 1)
    return True


def _black_corners(data, w, h, reach=18):
    """Pure black pixels of a BGRX image that touch one of its four corners."""
    found = set()
    for cx, cy, dx, dy in ((0, 0, 1, 1), (w - 1, 0, -1, 1), (0, h - 1, 1, -1), (w - 1, h - 1, -1, -1)):
        todo = [(0, 0)]
        while todo:
            i, j = todo.pop()
            x, y = cx + i * dx, cy + j * dy
            if not (0 <= i < reach and 0 <= j < reach and 0 <= x < w and 0 <= y < h) or (x, y) in found:
                continue
            o = (y * w + x) * 4
            if data[o:o + 3] != b"\0\0\0":
                continue
            found.add((x, y))
            todo += [(i + 1, j), (i, j + 1)]
    return found


class _Canvas(Gtk.Fixed):
    """As large as the screen, whatever is put in it: a long text in large letters must not stretch the window."""
    size = (1, 1)

    def do_get_preferred_width(self):
        return self.size[0], self.size[0]

    def do_get_preferred_height(self):
        return self.size[1], self.size[1]


class Snip(Gtk.Window):
    entry = None                # what a late timer finds once the window has let go of everything
    _closed = True

    def __init__(self, app, pixbuf, scale=1, on_close=None, wtype=Gtk.WindowType.POPUP):
        super().__init__(type=wtype)
        release_on_destroy(self)
        self.app, self.on_close = app, on_close
        self.sc = scale
        self.pix = self.frozen = pixbuf
        self.surface = Gdk.cairo_surface_create_from_pixbuf(pixbuf, 1, None)
        self.W = pixbuf.get_width() // scale
        self.H = pixbuf.get_height() // scale
        if wtype == Gtk.WindowType.POPUP:
            # Cinnamon keeps the mouse for its desklets, also under a window without a type; it lets go for a menu's
            self.set_type_hint(Gdk.WindowTypeHint.COMBO)
        self.set_keep_above(True)
        self.set_decorated(False)
        self.set_app_paintable(True)
        self.set_default_size(self.W, self.H)
        self.set_title("GlassDeck screenshot")

        cfg = self.cfg = getattr(getattr(app, "panel", None), "config", None)
        self.radius = 22 if (cfg is not None and cfg["snip_round"]) else 0
        self.sel = None                 # [x, y, w, h] in logical pixels
        self.tool = "select"
        self.color = STATE["color"]
        self.alpha = STATE["alpha"]
        self.size = STATE["size"]
        self.layers = STATE["layers"]
        self.hl = STATE["hl"]
        self.line_style = STATE["line"]
        self.items = []
        self.hist, self.redo = [], []   # snapshots of items, for undo / redo
        self.sel_item = None            # the shape being edited (layer mode)
        self.cur = None                 # the shape being drawn
        self.drag = None
        self.entry = None               # (text view, x, y) while text is being typed
        self.edit = None                # {"item", "new", "snap", "orig"} for that text
        self.tbox = None                # the box being dragged for a new text
        self._caret_on = True
        self.text_outline = STATE["outline"]
        self.outline_color = STATE["outline_color"]
        if STATE["text"] is None:
            STATE["text"] = textstyle.clean(self._kept("snip_text"))
        self.text_style = dict(STATE["text"])
        self._closed = False
        self.ctrl = False               # Ctrl held: shapes show a move badge
        self.alt = False                # Alt held: the window under the pointer lights up
        self.pointer = None
        self.windows = []               # [x, y, w, h] of the frozen windows, topmost first
        self.window_frames = []         # the same as (x, y, w, h, id) in screen pixels
        self._blur = None
        self.show_card = True
        self.avoid = None               # where the last stroke ended: the toolbar keeps clear of it
        self.show_hint = STATE["hint"]

        self.fixed = _Canvas()
        self.fixed.size = (self.W, self.H)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(self.W, self.H)
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                             | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK)
        self.area.connect("draw", self._draw)
        self.area.connect("button-press-event", self._press)
        self.area.connect("button-release-event", self._release)
        self.area.connect("motion-notify-event", self._motion)
        self.area.connect("scroll-event", self._scroll)
        self.fixed.put(self.area, 0, 0)
        self._build_toolbar()
        self._build_card()
        self.tips = Tips(self)
        self.fixed.put(self.tips, 0, 0)
        self._update_tips()
        self.tips.show_all()
        self.tips.hide()
        self.add(self.fixed)
        self.connect("key-press-event", self._key)
        self.connect("key-release-event", self._key_up)
        self.connect("map-event", lambda *a: GLib.idle_add(self._grab))
        # sees every click before the toolbar and canvas do
        self._first = Gtk.GestureMultiPress.new(self)
        self._first.set_button(0)
        self._first.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self._first.connect("pressed", self._first_press)

        if "snip" not in _styled:
            _styled.add("snip")
            css = Gtk.CssProvider()
            css.load_from_data(b"""
            .snip-btn, .snip-btn:hover, .snip-btn:active, .snip-btn:focus { padding: 0; min-width: 0; min-height: 0;
                       border: none; background: none; box-shadow: none; outline: none; }
            .snip-tip1 { color: white; font-size: 13pt; font-weight: 700; }
            .snip-tip2 { color: rgba(255,255,255,0.68); font-size: 10.5pt; }
            .snip-label { color: rgba(255,255,255,0.72); font-size: 9pt; font-weight: 600; }
            .snip-text, .snip-text text { background: transparent; color: transparent;
                                          caret-color: transparent; }
            .snip-text selection, .snip-text text selection { background-color: rgba(10,132,255,0.45);
                                          color: transparent; }
            .snip-entry { background: rgba(0,0,0,0.6); color: white; border: 1px solid #0a84ff;
                          border-radius: 8px; padding: 3px 8px; }
            entry.cp-entry.text-size { padding: 0 2px; }
            entry.cp-entry.font-search { font-family: inherit; }
            .font-frame { border: 1px solid #48484f; border-radius: 8px; background-color: #101013; }
            .font-frame scrollbar { background-color: #101013; border: none; }
            .font-frame scrollbar slider { background-color: #6a6a72; }
            treeview.view.font-list { background-color: #101013; color: #ffffff; }
            treeview.view.font-list:hover { background-color: #2c2c33; }
            treeview.view.font-list:selected { background-color: #0a84ff; color: #ffffff; }
            .snip-sep { background-color: rgba(255,255,255,0.18); min-width: 1px; }
            tooltip { background: #1c1c1e; color: white; border-radius: 8px; }
            tooltip * { color: white; }
        """)
            Gtk.StyleContext.add_provider_for_screen(
                Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 20)

    def _kept(self, key):
        try:
            return self.cfg[key]
        except (TypeError, KeyError):
            return None

    # ------------------------------------------------------- blurred glass
    def blurred(self):
        """The frozen screen, blurred, for the glass cards."""
        if self._blur is None:
            base = self._base()
            w, h = self.W, self.H
            tmp = base
            for div in (4, 12):
                sw, sh = max(1, w // div), max(1, h // div)
                small = cairo.ImageSurface(cairo.FORMAT_ARGB32, sw, sh)
                c = cairo.Context(small)
                c.scale(sw / w, sh / h)
                c.set_source_surface(tmp, 0, 0)
                c.get_source().set_filter(cairo.FILTER_BILINEAR)
                c.paint()
                big = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
                c = cairo.Context(big)
                c.scale(w / sw, h / sh)
                c.set_source_surface(small, 0, 0)
                c.get_source().set_filter(cairo.FILTER_BILINEAR)
                c.paint()
                tmp = big
            self._blur = tmp
        return self._blur

    # ---------------------------------------------------------- toolbar
    def _build_toolbar(self):
        bar = Glass(self, spacing=2)
        self.tool_btns = {}
        tips = {"select": tr("Move or resize the selection"), "pick": tr("Edit shapes"),
                "line": tr("Line"), "arrow": tr("Arrow"), "rect": tr("Rectangle"),
                "box": tr("Filled box"), "ellipse": tr("Ellipse"), "disc": tr("Filled ellipse"),
                "pen": tr("Pen"),
                "marker": tr("Highlighter"), "text": tr("Text"), "number": tr("Step number"),
                "pixelate": tr("Pixelate")}

        for kind in ("line", "arrow"):
            tips[kind] += "  ·  " + tr("Ctrl: straight or 45°")
        for kind in ("rect", "box"):
            tips[kind] += "  ·  " + tr("Ctrl: square")
        for kind in ("ellipse", "disc"):
            tips[kind] += "  ·  " + tr("Ctrl: circle")

        def sep():
            s = Gtk.Box()
            s.get_style_context().add_class("snip-sep")
            s.set_margin_top(7)
            s.set_margin_bottom(7)
            s.set_margin_start(4)
            s.set_margin_end(4)
            bar.pack_start(s, False, False, 0)
        for kind in TOOLS:
            if kind == "line":
                sep()
            b = IconButton(kind, tips[kind], self._pick_tool)
            self.tool_btns[kind] = b
            bar.pack_start(b, False, False, 0)
        sep()
        for kind, tip, fn in (("undo", tr("Undo") + "  Ctrl+Z", self._undo),
                              ("redo", tr("Redo") + "  Ctrl+Shift+Z", self._redo)):
            bar.pack_start(IconButton(kind, tip, lambda _k, f=fn: f()), False, False, 0)
        sep()
        for kind, tip, fn in (("help", tr("Tips") + "  F1", self._toggle_hint),
                              ("copy", tr("Copy") + "  Enter", self._copy),
                              ("save", tr("Save") + "  Ctrl+S", self._save),
                              ("pin", tr("Pin to screen"), self._pin),
                              ("close", tr("Close") + "  Esc", self.finish)):
            bar.pack_start(IconButton(kind, tip, lambda _k, f=fn: f()), False, False, 0)
        self.bar = bar
        self.fixed.put(bar, 0, 0)
        bar.show_all()
        bar.hide()
        self._sync_tools()

    def _build_card(self):
        card = Glass(self, Gtk.Orientation.VERTICAL, spacing=8, radius=18, matte=True)

        def label(text):
            l = Gtk.Label(label=text, xalign=0)
            l.get_style_context().add_class("snip-label")
            return l
        card.pack_start(label(tr("Color")), False, False, 0)
        self.swatches = []
        grid = Gtk.Grid(column_spacing=2, row_spacing=2)
        for r, row in enumerate(PALETTE):
            for c, col in enumerate(row):
                s = Swatch(col, self._pick_color)
                self.swatches.append(s)
                grid.attach(s, c, r, 1, 1)
        self.custom_btn = Swatch("custom", lambda _v: self._toggle_picker(), rainbow=True)
        grid.attach(self.custom_btn, 9, 0, 1, 2)
        card.pack_start(grid, False, False, 0)
        self.picker_rev = Gtk.Revealer()
        self.picker_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.picker = colorpick.ColorPanel(self._picker_color, self._style_begin, self._typing_done, self._dropper,
                                           timid=True)
        self.picker_rev.add(self.picker)
        card.pack_start(self.picker_rev, False, False, 0)
        card.pack_start(label(tr("Opacity")), False, False, 0)
        self.alpha_sl = Slider(0.1, 1.0, self.alpha, lambda v: "%d%%" % round(v * 100),
                               self._pick_alpha, self._style_begin)
        card.pack_start(self.alpha_sl, False, False, 0)
        self.size_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.size_box.pack_start(label(tr("Size")), False, False, 0)
        self.size_sl = Slider(1, 24, self.size, lambda v: "%d" % round(v),
                              self._pick_size, self._style_begin)
        self.size_box.pack_start(self.size_sl, False, False, 0)
        card.pack_start(self.size_box, False, False, 0)
        self.line_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.line_box.pack_start(label(tr("Line style")), False, False, 0)
        self.line_btn = StyleButton(self.line_style, lambda _v: self._toggle_styles(), wide=True)
        self.line_box.pack_start(self.line_btn, False, False, 0)
        self.style_rev = Gtk.Revealer()
        self.style_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        grid = Gtk.Grid(column_spacing=0, row_spacing=0)
        self.style_btns = []
        for i, value in enumerate(strokes.STYLES):
            b = StyleButton(value, self._pick_style)
            self.style_btns.append(b)
            grid.attach(b, i % 6, i // 6, 1, 1)
        self.style_rev.add(grid)
        self.line_box.pack_start(self.style_rev, False, False, 0)
        card.pack_start(self.line_box, False, False, 0)
        self.text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.text_box.pack_start(label(tr("Font")), False, False, 0)
        self.font_btn = FontButton(self.text_style["font"], self._toggle_fonts)
        self.text_box.pack_start(self.font_btn, False, False, 0)
        self.font_rev = Gtk.Revealer()
        self.font_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.font_list = textstyle.FontList(self._pick_font, self._close_fonts)
        self.font_rev.add(self.font_list)
        self.text_box.pack_start(self.font_rev, False, False, 0)
        self.text_box.pack_start(label(tr("Text size")), False, False, 0)
        self.text_size = TextSize(self.text_style["pt"], lambda v: self._set_text_style(pt=v), self._style_begin,
                                  self._typing_done)
        self.text_box.pack_start(self.text_size, False, False, 0)
        row = Gtk.Box()
        self.text_btns = {}
        for kind, tip in (("bold", tr("Bold")), ("italic", tr("Italic")), ("under", tr("Underline")),
                          ("left", tr("Align left")), ("center", tr("Center")), ("right", tr("Align right"))):
            b = IconButton(kind, tip, self._pick_text_button)
            b.set_size_request(34, 32)
            if kind == "left":
                gap = Gtk.Box()
                gap.get_style_context().add_class("snip-sep")
                for side in ("top", "bottom", "start", "end"):
                    getattr(gap, "set_margin_" + side)(7)
                row.pack_start(gap, False, False, 0)
            row.pack_start(b, False, False, 0)
            self.text_btns[kind] = b
        self.text_box.pack_start(row, False, False, 0)
        self.outline_tg = Toggle(tr("Outline"), tr("Outline around the letters"), self._toggle_outline)
        self.text_box.pack_start(self.outline_tg, False, False, 0)
        self.outline_more = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.outline_more.pack_start(label(tr("Outline color")), False, False, 0)
        self.outline_seg = Segment([("auto", tr("Auto")), ("pick", tr("Color"))], "auto", self._pick_outline_mode)
        self.outline_more.pack_start(self.outline_seg, False, False, 0)
        self.outline_grid = Gtk.Grid(column_spacing=2, row_spacing=2)
        self.outline_sw = []
        for i, col in enumerate(("#000000", "#ffffff", "#ff3b30", "#ff9500", "#ffcc00",
                                 "#34c759", "#0a84ff", "#af52de")):
            sw = Swatch(col, self._pick_outline_color)
            self.outline_sw.append(sw)
            self.outline_grid.attach(sw, i, 0, 1, 1)
        self.outline_custom = Swatch("custom", lambda _v: self._toggle_outline_picker(), rainbow=True)
        self.outline_grid.attach(self.outline_custom, 8, 0, 1, 1)
        self.outline_more.pack_start(self.outline_grid, False, False, 0)
        self.outline_picker_rev = Gtk.Revealer()
        self.outline_picker_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.outline_picker = colorpick.ColorPanel(self._outline_picker_color, self._style_begin, self._typing_done,
                                                   self._dropper, timid=True)
        self.outline_picker_rev.add(self.outline_picker)
        self.outline_more.pack_start(self.outline_picker_rev, False, False, 0)
        self.text_box.pack_start(self.outline_more, False, False, 0)
        card.pack_start(self.text_box, False, False, 0)
        self.layer_chip = Chip(tr("Layers"), tr("Layers: keep shapes separate so you can move, restyle or delete them. Off: drawing is flat."),
                               self._toggle_layers)
        card.pack_start(self.layer_chip, False, False, 2)
        self.round_chip = Chip(tr("Rounded corners"), tr("Give the screenshot squircle corners"),
                               self._toggle_round, "round")
        card.pack_start(self.round_chip, False, False, 0)
        self.editor_chip = Chip(tr("Open in editor"),
                                tr("Backgrounds, title and caption; your layers stay editable"),
                                self._open_editor, "editor")
        card.pack_start(self.editor_chip, False, False, 0)
        self.layer_list = LayerList(self)
        card.pack_start(self.layer_list, False, False, 0)
        self.hl_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.hl_box.pack_start(label(tr("Highlighter")), False, False, 0)
        self.hl_seg = Segment([("brush", tr("Brush")), ("shape", tr("Shape"))], STATE["hl"], self._pick_hl)
        self.hl_box.pack_start(self.hl_seg, False, False, 0)
        card.pack_start(self.hl_box, False, False, 0)
        self.card = card
        self._card_size = None
        card.connect("size-allocate", self._card_resized)
        self.fixed.put(card, 0, 0)
        card.show_all()
        self.outline_more.set_no_show_all(True)
        self.outline_grid.set_no_show_all(True)
        self.picker_rev.set_reveal_child(False)
        self.outline_picker_rev.set_reveal_child(False)
        self.style_rev.set_reveal_child(False)
        self.font_rev.set_reveal_child(False)
        card.hide()
        self._sync_tools()

    def _card_resized(self, _w, alloc):
        """The card grows and shrinks (colour picker sliding open, layer list):
        arrange the panels again for its new size."""
        size = (alloc.width, alloc.height)
        if size != self._card_size:
            self._card_size = size
            GLib.idle_add(self._place_toolbar)

    def _sync_tools(self):
        for k, b in self.tool_btns.items():
            b.set_active(k == self.tool)
            if k == "pick":
                b.set_visible(self.layers)
        for s in getattr(self, "swatches", ()):
            s.set_active(s.value.lower() == self.color.lower())
        if hasattr(self, "tips"):
            self._update_tips()
        if hasattr(self, "layer_list"):
            self._fit_card()
            kind = self.sel_item["kind"] if self.sel_item is not None else self.tool
            self.line_box.set_visible(kind in STYLED)
            self._mark_style()
            self.text_box.set_visible(kind == "text")
            self.size_box.set_visible(kind != "text")
            self._mark_text()
            self.outline_tg.set_active(self.text_outline)
            self.outline_more.set_visible(self.text_outline)
            self.outline_seg.set_value("pick" if self.outline_color else "auto")
            self.outline_grid.set_visible(self.text_outline and bool(self.outline_color))
            for sw in self.outline_sw:
                sw.set_active(bool(self.outline_color) and sw.value.lower() == self.outline_color.lower())
            self.hl_box.set_visible(self.tool == "marker" or (self.sel_item is not None and self.sel_item["kind"] == "marker"))
            GLib.idle_add(self._place_toolbar)
            self.custom_btn.set_active(self.picker_rev.get_reveal_child())
            self.layer_chip.set_active(self.layers)
            self.round_chip.set_active(bool(self.radius))
            self.alpha_sl.set_value(self.alpha)
            self.size_sl.set_value(self.size)

    # --- choosing tools and styles (they also restyle the shape being edited)
    def _pick_tool(self, kind):
        self._commit_text()
        self.tool = kind
        if kind != "pick":
            self.sel_item = None
        self._sync_tools()
        self._hover_cursor()
        self.area.queue_draw()

    def _style_begin(self):
        """Called when a style control is touched: remember the state for undo."""
        if self.sel_item is not None:
            self._push()

    def _apply_style(self, **kw):
        if self.sel_item is not None:
            self.sel_item.update(kw)
        elif self.edit:
            self.edit["item"].update(kw)
        self._place_entry()                     # the letters being typed may be larger now
        if hasattr(self, "saved") and (self.sel_item is not None or self.edit):
            self.saved = False
        self.area.queue_draw()

    # --- how a text looks
    def _set_text_style(self, **kw):
        self.text_style.update(kw)
        STATE["text"] = dict(self.text_style)
        _keep_text_style(self.cfg)
        self._apply_style(**kw)
        self._mark_text()

    def _pick_text(self, **kw):
        self._style_begin()
        self._set_text_style(**kw)

    def _pick_font(self, family, typing):
        self._pick_text(font=family)
        if not typing:                          # clicked: the keyboard goes back to the text, the list stays
            self._typing_done()

    def _pick_text_button(self, kind):
        if kind in textstyle.ALIGN:
            self._pick_text(align=kind)
        else:
            self._pick_text(**{kind: not self.text_style[kind]})

    def _mark_text(self):
        style = self.text_style
        for kind, b in self.text_btns.items():
            b.set_active(style["align"] == kind if kind in textstyle.ALIGN else style[kind])
        self.font_btn.show_font(style["font"])
        self.text_size.set_value(style["pt"])

    def _toggle_fonts(self):
        on = not self.font_rev.get_reveal_child()
        self._one_list(self.font_rev if on else None)
        if on:
            self.font_list.open(self.text_style["font"])
            self.font_list.search.set_can_focus(True)
            self.font_list.search.grab_focus()
        else:
            self._typing_done()

    def _close_fonts(self):
        self.font_rev.set_reveal_child(False)
        self._fit_card()
        self._typing_done()

    def _one_list(self, which):
        """One list open at a time: the card stays short."""
        for rev in (self.picker_rev, self.outline_picker_rev, self.style_rev, self.font_rev):
            rev.set_reveal_child(rev is which)
        self.custom_btn.set_active(which is self.picker_rev)
        self.outline_custom.set_active(which is self.outline_picker_rev)
        self._fit_card()
        GLib.idle_add(self._place_toolbar)

    def _fit_card(self):
        """On a low screen the lower part of the card makes room while a list is open."""
        low = self._screen(self.sel)[3] < 960 and any(rev.get_reveal_child() for rev in (
            self.picker_rev, self.outline_picker_rev, self.font_rev))
        for part in (self.layer_chip, self.round_chip, self.editor_chip):
            part.set_visible(not low)
        self.layer_list.set_visible(self.layers and not low)

    # --- the keyboard and the eyedropper
    def _typing_done(self):
        """A box of the card gives the keyboard back: to the text being typed, if there is one."""
        if self._closed:
            return
        if self.entry:
            self.entry[0].grab_focus()
        else:
            self.set_focus(None)

    def _dropper(self, done):
        def picked(code):
            if not self._closed:
                self.take_back()                # the mouse and the keyboard were the eyedropper's
                done(code)
        colorpick.Dropper(picked, self._dropper_shot())

    def _dropper_shot(self):
        return self.frozen, self.sc             # the screen as it was, without the shade over it

    def _toggle_outline(self):
        self._style_begin()
        self.text_outline = not self.text_outline
        STATE["outline"] = self.text_outline
        self._apply_style(outline=self.text_outline)
        self._sync_tools()

    def _pick_outline_mode(self, mode):
        self._style_begin()
        self.outline_color = (self.outline_color or "#ffffff") if mode == "pick" else None
        STATE["outline_color"] = self.outline_color
        self._apply_style(outline_color=self.outline_color)
        self._sync_tools()

    def _toggle_outline_picker(self):
        on = not self.outline_picker_rev.get_reveal_child()
        self._one_list(self.outline_picker_rev if on else None)
        if on:
            self.outline_picker.set_hex(self.outline_color or "#ffffff")

    def _outline_picker_color(self, c):
        self.outline_color = c
        STATE["outline_color"] = c
        self._apply_style(outline_color=c)
        for sw in self.outline_sw:
            sw.set_active(sw.value.lower() == c.lower())

    def _pick_outline_color(self, c):
        self._style_begin()
        self.outline_color = c
        STATE["outline_color"] = c
        self._apply_style(outline_color=c)
        self._sync_tools()

    def _pick_color(self, c):
        self._style_begin()
        self.color = c
        STATE["color"] = c
        self.picker.set_hex(c)
        self._apply_style(color=c)
        self._sync_tools()

    def _picker_color(self, c):
        self.color = c
        STATE["color"] = c
        self._apply_style(color=c)
        for s in self.swatches:
            s.set_active(s.value.lower() == c.lower())

    def _mark_style(self):
        self.line_btn.show_style(self.line_style)
        for b in self.style_btns:
            b.show_style(b.value, b.value == self.line_style)

    def _toggle_styles(self):
        self._one_list(self.style_rev if not self.style_rev.get_reveal_child() else None)

    def _pick_style(self, style):
        self._style_begin()
        self.line_style = style
        STATE["line"] = style
        self._apply_style(style=style)
        self.style_rev.set_reveal_child(False)
        self._mark_style()
        GLib.idle_add(self._place_toolbar)

    def _toggle_picker(self):
        self.picker.set_hex(self.color)
        self._one_list(self.picker_rev if not self.picker_rev.get_reveal_child() else None)

    def _pick_alpha(self, v):
        self.alpha = v
        STATE["alpha"] = v
        self._apply_style(alpha=v)

    def _pick_size(self, v):
        self.size = max(1, round(v))
        STATE["size"] = self.size
        self._apply_style(size=self.size)

    def _toggle_hint(self):
        self.show_hint = not self.show_hint
        STATE["hint"] = self.show_hint
        self._place_toolbar()

    def _update_tips(self):
        t = self.tool
        if t == "select":
            first = tr("Drag inside to move the selection  ·  drag a dot to resize  ·  Alt+click a window  ·  pick a tool to draw")
        elif t == "pick":
            first = tr("Click a shape to edit it  ·  drag to move it  ·  Delete removes it  ·  [ and ] change its order")
        elif t == "text":
            first = tr("Drag a box (or click) and type  ·  Enter starts a new line  ·  click outside or Esc to finish  ·  double-click a text to edit it")
        elif self.layers and t in ("line", "arrow"):
            first = tr("Drag to draw  ·  hold Ctrl for a straight or 45° line  ·  Ctrl + drag on a shape moves it  ·  wheel: size")
        elif self.layers and t in SQUARE:
            first = tr("Drag to draw  ·  hold Ctrl for a square or circle  ·  Ctrl + drag on a shape moves it  ·  wheel: size")
        elif self.layers:
            first = tr("Drag to draw  ·  hold Ctrl and drag a shape to move it  ·  mouse wheel changes the size")
        else:
            first = tr("Drag to draw  ·  mouse wheel changes the size  ·  Ctrl+Z undoes")
        self.tips.l1.set_text(first)
        self.tips.l2.set_text(tr("Space or right-click hides the panels  ·  the toolbar steps aside while you draw  ·  F1 hides this help"))

    def _pick_hl(self, v):
        self.hl = v
        STATE["hl"] = v
        if self.sel_item is not None and self.sel_item["kind"] == "marker":
            self._style_begin()
            self.sel_item["mode"] = v
            self.area.queue_draw()

    # --- layer panel actions
    def _layer_select(self, it):
        self.sel_item = it
        self._load_style(it)
        self.area.queue_draw()

    def _layer_toggle(self, it):
        self._push()
        it["hidden"] = not it.get("hidden", False)
        self.area.queue_draw()

    def _layer_delete(self, it):
        if it in self.items:
            self._push()
            self.items.remove(it)
            if self.sel_item is it:
                self.sel_item = None
            self.area.queue_draw()

    def _layer_move(self, it, d):
        i = self.items.index(it)
        j = i + d
        if 0 <= j < len(self.items):
            self._push()
            self.items[i], self.items[j] = self.items[j], self.items[i]
            self.area.queue_draw()

    def _toggle_round(self):
        self.radius = 0 if self.radius else 22
        if self.cfg is not None:
            self.cfg.set("snip_round", bool(self.radius))
        self.round_chip.set_active(bool(self.radius))
        self.area.queue_draw()

    def _toggle_layers(self):
        self.layers = not self.layers
        STATE["layers"] = self.layers
        if not self.layers:
            self.sel_item = None
            if self.tool == "pick":
                self.tool = "select"
        self._sync_tools()
        self.area.queue_draw()

    def _scroll(self, _w, ev):
        """The wheel changes the size, like Flameshot."""
        d = 1 if ev.direction == Gdk.ScrollDirection.UP else (-1 if ev.direction == Gdk.ScrollDirection.DOWN else 0)
        if d and self.text_box.get_visible():
            self.text_size.step(d)
            return True
        if d:
            self._style_begin()
            self._pick_size(min(24, max(1, self.size + d)))
            self.size_sl.set_value(self.size)
            return True

    # --- where the panels go. Positions are of the widgets, which carry a
    # Glass.PAD margin for their shadow; overlaps are judged on the visible part.
    def _screen(self, area=None):
        """The screen (x, y, w, h) with the middle of this area, or with the pointer: with several, what helps should not
        lie across two of them."""
        display = Gdk.Display.get_default()
        if area is None:
            _s, x, y = display.get_default_seat().get_pointer().get_position()
        else:
            x, y = area[0] + area[2] // 2, area[1] + area[3] // 2
        for i in range(display.get_n_monitors()):
            g = display.get_monitor(i).get_geometry()
            if g.x <= x < g.x + g.width and g.y <= y < g.y + g.height and g.width <= self.W and g.height <= self.H:
                return g.x, g.y, g.width, g.height
        return 0, 0, self.W, self.H

    def _clamp_spot(self, x, y, wd, ht):
        P = Glass.PAD
        X, Y, W, H = self._screen(self.sel)
        return (int(min(max(x, X - P), X + W - wd + P)), int(min(max(y, Y - P), Y + H - ht + P)))

    @staticmethod
    def _visible(spot, size, grow=0):
        P = Glass.PAD
        return (spot[0] + P - grow, spot[1] + P - grow, size[0] - 2 * P + 2 * grow, size[1] - 2 * P + 2 * grow)

    @staticmethod
    def _overlap(a, b):
        wd = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
        ht = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
        return wd * ht if wd > 0 and ht > 0 else 0

    def _bar_spots(self, bw, bh):
        """Places for the toolbar, the natural ones (by the selection) first."""
        x, y, w, h = self.sel
        P = Glass.PAD
        X, Y, W, H = self._screen(self.sel)
        right, left = x + w - bw + P, x - P
        spots = []
        for yy, ok in ((y + h + 2 - P + 8, y + h + bh - 2 * P + 10 <= Y + H),
                       (y - bh + P - 8, y - bh + 2 * P - 10 >= Y)):
            if ok:
                spots += [(right, yy), (left, yy)]
        ins_b, ins_t = y + h - bh + P - 8, y + 8 - P
        spots += [(right - 8, ins_b), (left + 8, ins_b), (right - 8, ins_t), (left + 8, ins_t)]
        mid = X + (W - bw) // 2                      # last resort: along the screen edges
        low, high = Y + H - bh + P - 8, Y + 8 - P
        spots += [(mid, low), (X - P + 8, low), (X + W - bw + P - 8, low), (mid, high)]
        return [self._clamp_spot(sx, sy, bw, bh) for sx, sy in spots]

    def _card_spots(self, cw, ch, under):
        """Beside the selection if there is room, otherwise on a screen edge."""
        x, y, w, h = self.sel
        P = Glass.PAD
        X, Y, W, H = self._screen(self.sel)
        spots = []
        if x + w + 8 + cw - 2 * P <= X + W:
            spots += [(x + w + 8 - P, y - P), (x + w + 8 - P, y + h - ch + P)]
        if x - 8 - cw + 2 * P >= X:
            spots += [(x - 8 - cw + P, y - P), (x - 8 - cw + P, y + h - ch + P)]
        # under or over the selection, leaving room for the toolbar
        for yy, ok in ((y + h + under + 16 - P, y + h + under + 16 + ch - 2 * P <= Y + H),
                       (y - under - 16 - ch + P, y - under - 16 - ch + 2 * P >= Y)):
            if ok:
                spots += [(x + w - cw + P, yy), (x - P, yy)]
        lx, rx = X + 8 - P, X + W - cw + P - 8
        mid, low, high = Y + (H - ch) // 2, Y + H - ch + P - 8, Y + 8 - P
        spots += [(lx, mid), (rx, mid), (lx, high), (rx, high), (lx, low), (rx, low)]
        return [self._clamp_spot(sx, sy, cw, ch) for sx, sy in spots]

    def _arrange(self, bar, card):
        """-> (bar spot, card spot) that do not cover each other, stay off the
        selection where possible and off the last stroke."""
        sel = tuple(self.sel)
        near = None
        if self.avoid:
            ax, ay = self.avoid
            near = (ax - 70, ay - 70, 140, 140)
        def gap(v):                                     # how far the card is from the selection
            dx = max(sel[0] - (v[0] + v[2]), v[0] - (sel[0] + sel[2]), 0)
            dy = max(sel[1] - (v[1] + v[3]), v[1] - (sel[1] + sel[3]), 0)
            return math.hypot(dx, dy)
        cards = [(i, c, self._visible(c, card))
                 for i, c in enumerate(self._card_spots(card[0], card[1], bar[1] - 2 * Glass.PAD))]
        best = None
        for bi, b in enumerate(self._bar_spots(*bar)):
            bv = self._visible(b, bar)
            apart = self._visible(b, bar, 6)            # keep a little air between them
            hit = bool(near and self._overlap(bv, near))
            bar_sel = self._overlap(bv, sel)
            for ci, c, cv in cards:
                score = (self._overlap(apart, cv), hit, self._overlap(cv, sel), bar_sel,
                         bi * 120 + gap(cv), ci)
                if best is None or score < best[0]:
                    best = (score, b, c)
        return best[1], best[2]

    def _place_toolbar(self):
        if not self.sel or not self.show_card:
            self.bar.hide()
            self.card.hide()
            self.tips.hide()
            return False
        self.bar.show()
        self.card.show()
        _m, nat = self.bar.get_preferred_size()
        _m, cn = self.card.get_preferred_size()
        bar, card = (nat.width, nat.height), (cn.width, cn.height)
        bspot, cspot = self._arrange(bar, card)
        self.fixed.move(self.bar, *bspot)
        self.fixed.move(self.card, *cspot)
        if self.show_hint and not self.entry:
            self.tips.show()
            _m, tn = self.tips.get_preferred_size()
            tip = (tn.width, tn.height)
            taken = (self._visible(bspot, bar, 6), self._visible(cspot, card, 6))
            X, Y, W, H = self._screen(self.sel)
            mid = X + (W - tn.width) // 2
            options = [(mid, Y + 6 - Glass.PAD), (mid, Y + H - tn.height + Glass.PAD - 6)]

            def cost(spot):
                v = self._visible(spot, tip)
                return (sum(self._overlap(v, r) for r in taken), self._overlap(v, tuple(self.sel)))
            spot = min(options, key=cost)
            if cost(spot)[0]:                           # no free place: better no tips than covered buttons
                self.tips.hide()
            else:
                self.fixed.move(self.tips, *spot)
        else:
            self.tips.hide()
        return False

    # ------------------------------------------------------------ input
    def _first_press(self, gesture, *_):
        """A click on the capture screen while the control panel is open over it
        only closes the panel, as a click outside the panel always does."""
        panel = getattr(self.app, "panel", None)
        if panel is not None and panel.visible_now:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            panel.hide_panel()

    def take_back(self):
        if not self._closed:
            self._grab_tries = 0
            GLib.idle_add(self._grab)

    def _grab(self):
        win = self.get_window()
        if win is None or self._closed:
            return False
        seat = Gdk.Display.get_default().get_default_seat()
        status = seat.grab(win, Gdk.SeatCapabilities.ALL, True, None, None, None, None)
        if status != Gdk.GrabStatus.SUCCESS:
            self._grab_tries = getattr(self, "_grab_tries", 0) + 1
            if self._grab_tries < 20:
                GLib.timeout_add(100, self._grab)
            else:
                self.finish()
            return False
        self._seat = seat
        try:
            ev = Gdk.Event.new(Gdk.EventType.FOCUS_CHANGE)
            ev.focus_change.window = win
            ev.focus_change.send_event = 1
            ev.focus_change.in_ = 1
            self.send_focus_change(ev)
        except Exception:
            pass
        self._hover_cursor()
        return False

    def _set_cursor(self, name):
        win = self.area.get_window()
        if win is not None:
            win.set_cursor(Gdk.Cursor.new_from_name(Gdk.Display.get_default(), name))

    def _hover_cursor(self):
        self._set_cursor("crosshair" if (self.sel is None or self.tool not in ("select", "pick"))
                         else "default")

    def _hit(self, x, y):
        """-> 'move', a handle name such as 'nw', or None."""
        if not self.sel:
            return None
        sx, sy, sw, sh = self.sel
        hs = HANDLE + 4

        def side(at, start, size, first, last):
            inner = min(hs, size / 4)           # half of a small frame stays free to carry it by
            if start - hs <= at <= start + inner:
                return first
            return last if start + size - inner <= at <= start + size + hs else ""
        n, e = side(y, sy, sh, "n", "s"), side(x, sx, sw, "w", "e")
        if sx - hs <= x <= sx + sw + hs and sy - hs <= y <= sy + sh + hs:
            if n or e:
                return n + e
            if sx <= x <= sx + sw and sy <= y <= sy + sh:
                return "move"
        return None

    def _room(self):
        """(left, top, right, bottom) where a shape may be drawn."""
        x, y, w, h = self.sel
        return x, y, x + w, y + h

    def _clamp(self, x, y):
        return min(max(x, 0), self.W), min(max(y, 0), self.H)

    def _at(self, ev):
        """Where the pointer is on the canvas, also when the event came by way of a button above it."""
        x, y = ev.x, ev.y
        win = self.get_window()
        if win is not None and getattr(ev, "window", None) is not None:
            _ok, ox, oy = win.get_origin()
            x, y = ev.x_root - ox, ev.y_root - oy
        return self._clamp(x, y)

    def _to_edge(self, x, y):
        """The pointer stops one pixel short of the right and lower end; the frame should not."""
        return (self.W if x >= self.W - 1 else x), (self.H if y >= self.H - 1 else y)

    def _hold(self, on):
        """While the button is down everything goes to the canvas: let go above a button of the card, the frame would
        never hear of it and follow the pointer on."""
        if on != getattr(self, "_held", False):
            self._held = on
            (self.area.grab_add if on else self.area.grab_remove)()

    def _room_clamp(self, x, y):
        l, t, r, b = self._room()
        return min(max(x, l), r), min(max(y, t), b)

    def _inside(self, x, y):
        if not self.sel:
            return False
        l, t, r, b = self._room()
        return l <= x <= r and t <= y <= b

    def _press(self, _w, ev):
        if ev.button == 3:                      # right click: show / hide the panels
            self.show_card = not self.show_card
            self._place_toolbar()
            return True
        if ev.button != 1:
            return False
        was = self.edit["item"] if self.edit else None
        if isinstance(self.get_focus(), Gtk.Entry):
            self.set_focus(None)                # the keyboard is for the picture again
        self._commit_text()
        x, y = self._at(ev)
        self._hold(True)
        self.bar.hide()                         # the toolbar and tips step aside while you draw
        self.tips.hide()
        double = getattr(ev, "type", None) == Gdk.EventType._2BUTTON_PRESS
        if double or self.tool == "text":       # a click on a text edits that text, not a new one
            for it in reversed(self.items):
                if it["kind"] == "text" and not it.get("hidden") and hit_item(it, x, y):
                    self._begin_text(it, False)
                    return True
            if double and was is not None and was not in self.items:
                return True                     # the second click of a double click that made a new box
        if ev.state & Gdk.ModifierType.MOD1_MASK:       # Alt + click: that whole window
            rect = self._window_at(x, y)
            if rect:
                self._commit_text()
                self.sel, self.sel_item, self.drag = rect, None, None
                self._bring_forward(x, y)
                self.area.queue_draw()
                return True
        grip = self._grip_at(x, y)
        if grip:                                        # resize the selected shape
            self._start_grip(grip, x, y)
            self.area.queue_draw()
            return True
        if ev.state & Gdk.ModifierType.CONTROL_MASK and self.layers and self._inside(x, y):
            it = self._badge_at(x, y)
            if it is not None:                          # its move badge
                self.sel_item = it
                self._push()
                self.drag = ("item", x, y, copy.deepcopy(it["pts"]))
                self._load_style(it)
                self.area.queue_draw()
                return True
            if self._pick_at(x, y):                     # Ctrl + drag moves a shape, like Photoshop
                return True
        if self.tool == "pick" and self.sel:
            self._pick_at(x, y)
            return True
        if self.tool not in ("select", "pick") and self.sel:
            if self._inside(x, y):
                self._start_item(x, y)
            return True
        hit = self._hit(x, y)
        if hit == "move":
            self.drag = ("move", x, y, list(self.sel))
        elif hit:
            self.drag = ("resize", hit, list(self.sel))
        else:
            self._use_pixels(self.frozen)
            self.sel = [x, y, 0, 0]
            self.avoid = None
            self.items, self.hist, self.redo = [], [], []
            self.sel_item = None
            self.drag = ("new", *self._to_edge(x, y))
        self.card.hide()                        # and the card, while the frame is changed
        self.area.queue_draw()
        return True

    def _set_ctrl(self, on):
        if on != self.ctrl:
            self.ctrl = on
            if self.pointer:                    # apply at once, without waiting for the mouse
                if self.cur and self.cur["kind"] in SQUARE + ("line", "arrow"):
                    self._extend_item(*self.pointer)
                elif self.drag and self.drag[0] == "grip":
                    self._drag_grip(*self.pointer)
            self.area.queue_draw()

    def _constrain(self, a, b, kind):
        """Where the far end goes while Ctrl is held: a line turns in steps of
        45 degrees, a box or ellipse keeps equal sides.  Stays in the selection."""
        ax, ay = a
        dx, dy = b[0] - ax, b[1] - ay
        if kind in ("line", "arrow"):
            angle = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
            ex, ey = round(math.cos(angle), 6), round(math.sin(angle), 6)
            length = max(0.0, (dx * ex + dy * ey) / (ex * ex + ey * ey))
        else:
            ex, ey = math.copysign(1, dx), math.copysign(1, dy)
            length = max(abs(dx), abs(dy))
        x0, y0, x1, y1 = self._room()
        for pos, e, lo, hi in ((ax, ex, x0, x1), (ay, ey, y0, y1)):
            if e > 1e-6:
                length = min(length, (hi - pos) / e)
            elif e < -1e-6:
                length = min(length, (lo - pos) / e)
        length = max(0.0, length)
        return ax + ex * length, ay + ey * length

    def _key_up(self, _w, ev):
        if ev.keyval in (Gdk.KEY_Control_L, Gdk.KEY_Control_R):
            self._set_ctrl(False)
        elif ev.keyval in (Gdk.KEY_Alt_L, Gdk.KEY_Alt_R, Gdk.KEY_Meta_L, Gdk.KEY_Meta_R):
            self._set_alt(False)
        return False

    def _set_alt(self, on):
        if on != self.alt and self.windows:
            self.alt = on
            self.area.queue_draw()

    def _window_at(self, x, y):
        """The part on screen of the topmost window under (x, y), or None."""
        for wx, wy, ww, wh in self.windows:
            if wx <= x < wx + ww and wy <= y < wy + wh:
                l, t = max(0, wx), max(0, wy)
                return [l, t, min(self.W, wx + ww) - l, min(self.H, wy + wh) - t]
        return None

    def _use_pixels(self, pix):
        if pix is not self.pix:
            self.pix = pix
            self.surface = Gdk.cairo_surface_create_from_pixbuf(pix, 1, None)
            self.__dict__.pop("_base_s", None)

    def _bring_forward(self, x, y):
        """Show the picked window whole: paint its own pixels over whatever
        was covering it on the frozen screen."""
        self._use_pixels(self.frozen)
        for (wx, wy, ww, wh), frame in zip(self.windows, self.window_frames):
            if wx <= x < wx + ww and wy <= y < wy + wh:
                got = be.X11Windows.pixels(frame[4], *frame[:4])
                break
        else:
            return
        if not got:
            return
        gx, gy, gw, gh, depth, data = got
        fmt = cairo.FORMAT_ARGB32 if depth == 32 else cairo.FORMAT_RGB24
        own = cairo.ImageSurface.create_for_data(bytearray(data), fmt, gw, gh, gw * 4)
        width, height = self.frozen.get_width(), self.frozen.get_height()
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        cr = cairo.Context(surf)
        screen = Gdk.cairo_surface_create_from_pixbuf(self.frozen, 1, None)
        cr.set_source_surface(screen, 0, 0)
        cr.paint()
        cr.set_source_surface(own, gx, gy)
        cr.paint()
        if depth == 24:             # no alpha: outside the rounded corners is plain black
            for px, py in _black_corners(data, gw, gh):
                cr.rectangle(gx + px, gy + py, 1, 1)
            cr.set_source_surface(screen, 0, 0)
            cr.fill()
        self._use_pixels(Gdk.pixbuf_get_from_surface(surf, 0, 0, width, height))

    def _draw_window_pick(self, cr):
        rect = self._window_at(*self.pointer) if self.alt and self.pointer else None
        if rect:
            cr.rectangle(*rect)
            cr.set_source_rgba(*ACCENT, 0.22)
            cr.fill_preserve()
            cr.set_source_rgba(*ACCENT, 1)
            cr.set_line_width(3)
            cr.stroke()

    @staticmethod
    def _centre(it):
        x0, y0, x1, y1 = bbox(it)
        return (x0 + x1) / 2, (y0 + y1) / 2

    def _badge_at(self, x, y):
        for it in reversed(self.items):
            if not it.get("hidden"):
                cx, cy = self._centre(it)
                if math.hypot(x - cx, y - cy) <= 15:
                    return it
        return None

    def _grips(self, it):
        """[(name, x, y)] handles of a selected shape: the ends of a line or
        arrow, a box around the others, one corner for text and step numbers."""
        k, pts = it["kind"], it["pts"]
        if k in ("line", "arrow") and len(pts) >= 2:
            return [("p0",) + tuple(pts[0]), ("p1",) + tuple(pts[-1])]
        if k == "number":
            x0, y0, x1, y1 = bbox(it)
            return [("size", x1, y1)]
        if k == "text":                                 # the box the text sits in; its size is the Size slider
            l, t, r, b = bbox(it)
        else:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            l, r, t, b = min(xs), max(xs), min(ys), max(ys)
        mx, my = (l + r) / 2, (t + b) / 2
        return [("nw", l, t), ("n", mx, t), ("ne", r, t), ("w", l, my), ("e", r, my),
                ("sw", l, b), ("s", mx, b), ("se", r, b)]

    def _grip_at(self, x, y):
        it = self.sel_item
        if it is None or it.get("hidden") or it not in self.items:
            return None
        return next((n for n, gx, gy in self._grips(it) if math.hypot(x - gx, y - gy) <= 9), None)

    def _start_grip(self, name, x, y):
        it = self.sel_item
        self._push()
        if it["kind"] == "text":
            x0, y0, x1, y1 = bbox(it)
            it["pts"] = [(x0, y0), (x1, y1)]
        self.drag = ("grip", name, list(it["pts"]), bbox(it), it["size"])

    def _drag_grip(self, x, y):
        _k, name, pts, box, size = self.drag
        it = self.sel_item
        if self.ctrl:
            if name in ("p0", "p1"):
                x, y = self._constrain(pts[-1] if name == "p0" else pts[0], (x, y), it["kind"])
            elif len(name) == 2 and it["kind"] in SQUARE:       # a corner: the opposite one stays
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                anchor = (max(xs) if "w" in name else min(xs), max(ys) if "n" in name else min(ys))
                x, y = self._constrain(anchor, (x, y), it["kind"])
        if name == "p0":
            it["pts"] = [(x, y), pts[-1]]
        elif name == "p1":
            it["pts"] = [pts[0], (x, y)]
        elif name == "size" and it["kind"] == "number":
            cx, cy = pts[0]
            it["size"] = int(min(40, max(1, round((max(abs(x - cx), abs(y - cy)) - 8) / 1.3))))
        elif name == "size":
            ratio = max(0.05, (x - box[0]) / max(1.0, box[2] - box[0]))
            it["size"] = int(min(60, max(1, round(((8 + size * 1.1) * ratio - 8) / 1.1))))
        else:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            l, r, t, b = min(xs), max(xs), min(ys), max(ys)
            nl, nr = (x if "w" in name else l), (x if "e" in name else r)
            nt, nb = (y if "n" in name else t), (y if "s" in name else b)
            sx = (nr - nl) / (r - l) if r > l else 1.0
            sy = (nb - nt) / (b - t) if b > t else 1.0
            it["pts"] = [(nl + (px - l) * sx, nt + (py - t) * sy) for px, py in pts]

    def _draw_shape_controls(self, cr):
        if self.tbox:
            x0, y0, x1, y1 = self.tbox
            cr.rectangle(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
            cr.set_source_rgba(*ACCENT, 0.95)
            cr.set_line_width(1.5)
            cr.set_dash([5, 4])
            cr.stroke()
            cr.set_dash([])
        if self.ctrl and self.layers and not self.cur:
            for it in self.items:
                if it.get("hidden"):
                    continue
                cx, cy = self._centre(it)
                cr.arc(cx, cy, 13, 0, 2 * math.pi)
                cr.set_source_rgba(*ACCENT, 0.95)
                cr.fill_preserve()
                cr.set_source_rgb(1, 1, 1)
                cr.set_line_width(1.5)
                cr.stroke()
                cr.save()
                cr.translate(cx - 13, cy - 13)
                _icon(cr, "select", 26, 26, (1, 1, 1, 1))
                cr.restore()
        it = self.sel_item
        if it is not None and not it.get("hidden") and it in self.items:
            for _n, gx, gy in self._grips(it):
                cr.rectangle(gx - 4.5, gy - 4.5, 9, 9)
                cr.set_source_rgb(1, 1, 1)
                cr.fill_preserve()
                cr.set_source_rgba(*ACCENT, 1)
                cr.set_line_width(1.6)
                cr.stroke()

    def _pick_at(self, x, y):
        for it in reversed(self.items):
            if not it.get("hidden") and hit_item(it, x, y):
                self.sel_item = it
                self._push()
                self.drag = ("item", x, y, copy.deepcopy(it["pts"]))
                self._load_style(it)
                self.area.queue_draw()
                return True
        if self.tool == "pick":
            self.sel_item = None
        self.area.queue_draw()
        return False

    def _load_style(self, it):
        self.color, self.alpha = it["color"], it.get("alpha", 1.0)
        if it["kind"] != "text":
            self.size = it["size"]
        self.picker.set_hex(self.color)
        if it["kind"] in STYLED:
            self.line_style = it.get("style", "solid")
        if it["kind"] == "text":
            self.text_outline = it.get("outline", True)
            self.outline_color = it.get("outline_color")
            self.text_style = {k: it.get(k, v) for k, v in textstyle.DEFAULT.items()}
            self.text_style["pt"] = textstyle.points(it)
        if it["kind"] == "marker":
            self.hl = it.get("mode", "brush")
            self.hl_seg.set_value(self.hl)
        self._sync_tools()

    def _motion(self, _w, ev):
        x, y = self._at(ev)
        if (self.drag or self.cur) and not ev.state & Gdk.ModifierType.BUTTON1_MASK:
            self._let_go(x, y)                  # the button came up where we did not see it
        self.pointer = (x, y)
        self._set_ctrl(bool(ev.state & Gdk.ModifierType.CONTROL_MASK))
        self._set_alt(bool(ev.state & Gdk.ModifierType.MOD1_MASK))
        if self.cur:
            self._extend_item(x, y)
        elif self.drag:
            kind = self.drag[0]
            if kind == "grip":
                self._drag_grip(x, y)
            elif kind == "item":
                _k, x0, y0, pts0 = self.drag
                self.sel_item["pts"] = [(px + x - x0, py + y - y0) for px, py in pts0]
            elif kind == "textbox":
                self.tbox = [self.drag[1], self.drag[2], x, y]
            elif kind == "new":
                _k, x0, y0 = self.drag
                x, y = self._to_edge(x, y)
                self.sel = [min(x0, x), min(y0, y), abs(x - x0), abs(y - y0)]
            elif kind == "move":
                _k, x0, y0, s0 = self.drag
                nx = min(max(s0[0] + x - x0, 0), self.W - s0[2])
                ny = min(max(s0[1] + y - y0, 0), self.H - s0[3])
                dx, dy = nx - self.sel[0], ny - self.sel[1]
                if dx or dy:                    # the drawings travel with the selection
                    for it in self.items:
                        it["pts"] = [(px + dx, py + dy) for px, py in it["pts"]]
                self.sel = [nx, ny, s0[2], s0[3]]
            else:
                _k, hit, s0 = self.drag
                x, y = self._to_edge(x, y)
                l, t, r, b = s0[0], s0[1], s0[0] + s0[2], s0[1] + s0[3]
                if "w" in hit:
                    l = x
                if "e" in hit:
                    r = x
                if "n" in hit:
                    t = y
                if "s" in hit:
                    b = y
                self.sel = [min(l, r), min(t, b), abs(r - l), abs(b - t)]
        else:
            self._hover(x, y)
        self.area.queue_draw()
        return True

    def _hover(self, x, y):
        grip = self._grip_at(x, y)
        if grip:
            return self._set_cursor({"n": "ns-resize", "s": "ns-resize", "e": "ew-resize",
                                     "w": "ew-resize", "nw": "nwse-resize", "se": "nwse-resize",
                                     "ne": "nesw-resize", "sw": "nesw-resize",
                                     "size": "nwse-resize"}.get(grip, "crosshair"))
        if self.ctrl and self.layers and (self._badge_at(x, y) is not None or any(
                hit_item(it, x, y) for it in self.items if not it.get("hidden"))):
            return self._set_cursor("move")
        if self.tool == "pick" and self.sel:
            over = any(hit_item(it, x, y) for it in self.items if not it.get("hidden"))
            return self._set_cursor("move" if over else "default")
        if self.tool not in ("select", "pick") and self.sel:
            return self._set_cursor("crosshair")
        hit = self._hit(x, y) if self.sel else None
        self._set_cursor({"move": "move", "n": "ns-resize", "s": "ns-resize", "e": "ew-resize",
                          "w": "ew-resize", "nw": "nwse-resize", "se": "nwse-resize",
                          "ne": "nesw-resize", "sw": "nesw-resize"}.get(hit, "crosshair"))

    def _release(self, _w, ev):
        if ev.button != 1:
            return False
        self._let_go(*self._at(ev))
        return True

    def _let_go(self, x, y):
        self._hold(False)
        self.avoid = (x, y)
        if self.cur:
            self._end_item()
        elif self.drag and self.drag[0] == "textbox":
            self._finish_textbox(*self._room_clamp(x, y))
        elif self.drag:
            self.drag = None
            if self.sel and (self.sel[2] < 4 or self.sel[3] < 4):
                self.sel = None
        self._place_toolbar()
        self.area.queue_draw()

    # ------------------------------------------------------ annotations
    def _push(self):
        self.hist.append(copy.deepcopy(self.items))
        self.redo = []

    def _restore(self, items):
        self.items = items
        self.sel_item = None
        self.area.queue_draw()

    def _undo(self):
        self._commit_text()
        if self.hist:
            self.redo.append(copy.deepcopy(self.items))
            self._restore(self.hist.pop())

    def _redo(self):
        if self.redo:
            self.hist.append(copy.deepcopy(self.items))
            self._restore(self.redo.pop())

    def _next_number(self):
        return max([i.get("n", 0) for i in self.items if i["kind"] == "number"] + [0]) + 1

    def _new_item(self, kind, x, y):
        it = {"kind": kind, "color": self.color, "alpha": self.alpha, "size": self.size,
              "pts": [(x, y)]}
        if kind in STYLED:
            it["style"] = self.line_style
        if kind == "marker":
            it["mode"] = self.hl
        if kind == "text":
            it["text"] = ""
            it["outline"] = self.text_outline
            it["outline_color"] = self.outline_color
            it.update(self.text_style)
        return it

    def _start_item(self, x, y):
        k = self.tool
        if k == "text":                         # drag a box, or click, then type
            self.drag = ("textbox", x, y)
            self.tbox = [x, y, x, y]
            return
        item = self._new_item(k, x, y)
        if k == "number":
            self._push()
            item["n"] = self._next_number()
            self.items.append(item)
            self.area.queue_draw()
            return
        self.cur = item
        self.area.queue_draw()

    def _extend_item(self, x, y):
        k = self.cur["kind"]
        if k == "pen" or (k == "marker" and self.cur.get("mode") != "shape"):
            self.cur["pts"].append((x, y))
        else:
            pts = self.cur["pts"]
            if self.ctrl and k in SQUARE + ("line", "arrow"):
                x, y = self._constrain(pts[0], (x, y), k)
            if len(pts) == 1:
                pts.append((x, y))
            else:
                pts[1] = (x, y)

    def _end_item(self):
        item, self.cur = self.cur, None
        pts = item["pts"]
        if len(pts) >= 2 and (abs(pts[-1][0] - pts[0][0]) + abs(pts[-1][1] - pts[0][1]) > 3):
            self._push()
            self.items.append(item)

    # ---------------------------------------------------------- typing text
    def _live(self):
        """Everything to paint: the shapes, the one being drawn, the text being typed."""
        out = list(self.items)
        if self.cur:
            out.append(self.cur)
        if self.edit and self.edit["new"]:
            out.append(self.edit["item"])
        return out

    def _to_screen(self, x, y):
        """Where a point of the picture is in the drawing area, and the zoom there."""
        return x, y, 1.0

    def _begin_text(self, it, new):
        """Edit a text where it stands: the letters are drawn by the picture
        itself, so they show up as you type; a see-through text view takes the keys."""
        self._commit_text()
        self.edit = {"item": it, "new": new, "orig": it["text"],
                     "snap": None if new else copy.deepcopy(self.items)}
        tv = Gtk.TextView()
        tv.get_style_context().add_class("snip-text")
        tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR if len(it["pts"]) >= 2 else Gtk.WrapMode.NONE)
        tv.set_cursor_visible(False)
        tv.get_buffer().set_text(it["text"])
        tv.get_buffer().connect("changed", self._text_changed)
        tv.connect("preedit-changed", self._preedit)
        tv.get_buffer().connect("notify::cursor-position", lambda *_: self._caret_reset())
        x, y = _text_origin(it)
        self.entry = (tv, x, y)
        self.fixed.put(tv, 0, 0)
        self._place_entry()
        tv.show()
        if new:
            self.sel_item = None                # colour and size are for what is being typed, not for an older shape
            self._sync_tools()
        else:
            self.sel_item = it
            self._load_style(it)
        self._caret_on = True
        GLib.timeout_add(530, self._blink)

        def focus():
            tv.grab_focus()
            tv.get_buffer().place_cursor(tv.get_buffer().get_end_iter())
            return False
        GLib.idle_add(focus)
        self.area.queue_draw()

    def _blink(self):
        if not self.entry:
            return False
        self._caret_on = not self._caret_on
        self.area.queue_draw()
        return True

    def _caret_reset(self):
        self._caret_on = True
        self.area.queue_draw()

    def _preedit(self, tv, pre):
        """Show what an input method (Vietnamese, Chinese...) is still composing,
        before it is committed with a space."""
        if not self.edit:
            return
        it = self.edit["item"]
        buf = tv.get_buffer()
        if pre:
            it["_pre"], it["_at"] = pre, buf.get_iter_at_mark(buf.get_insert()).get_offset()
        else:
            it.pop("_pre", None)
            it.pop("_at", None)
        self._place_entry()
        self._caret_reset()

    def _text_changed(self, buf):
        if not self.edit:
            return
        it = self.edit["item"]
        it["text"] = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        if hasattr(self, "saved"):
            self.saved = False
        self._place_entry()
        self._caret_reset()

    def _place_entry(self):
        if not self.entry:
            return
        tv = self.entry[0]
        it = self.edit["item"]
        x0, y0, x1, y1 = bbox(it)
        sx, sy, z = self._to_screen(x0, y0)
        boxed = len(it["pts"]) >= 2
        w = (x1 - x0) if boxed else max(160, x1 - x0 + 80)
        tv.set_size_request(max(8, int(w * z)), max(8, int((y1 - y0) * z)))
        _al, just, share = textstyle.ALIGN[it.get("align", "left")]
        tv.set_justification(just)
        tv.override_font(textstyle.description(it, z))
        self.fixed.move(tv, int(sx - (w - (x1 - x0)) * z * share), int(sy))

    def _edit_marks(self, cr, it, lay, x, y):
        """The dashed frame and the caret of the text being typed."""
        x0, y0, x1, y1 = bbox(it)
        cr.save()
        cr.rectangle(x0 - 3, y0 - 3, x1 - x0 + 6, y1 - y0 + 6)
        cr.set_source_rgba(*ACCENT, 0.95)
        cr.set_line_width(1.2)
        cr.set_dash([4, 3])
        cr.stroke()
        cr.restore()
        if self._caret_on and self.entry:
            buf = self.entry[0].get_buffer()
            before = buf.get_text(buf.get_start_iter(), buf.get_iter_at_mark(buf.get_insert()), False)
            pos = lay.get_cursor_pos(len((before + it.get("_pre", "")).encode()))[0]
            cx, cy = x + pos.x / Pango.SCALE, y + pos.y / Pango.SCALE
            cr.move_to(cx, cy)
            cr.line_to(cx, cy + pos.height / Pango.SCALE)
            cr.set_source_rgb(1, 1, 1)
            cr.set_line_width(3.2)
            cr.stroke_preserve()
            cr.set_source_rgb(*ACCENT)
            cr.set_line_width(1.6)
            cr.stroke()

    def _finish_textbox(self, x, y):
        _k, x0, y0 = self.drag
        self.drag, self.tbox = None, None
        it = self._new_item("text", x0, y0)
        if abs(x - x0) > 14 and abs(y - y0) > 8:
            it["pts"] = [(x0, y0), (x, y)]
        self._begin_text(it, True)

    def _commit_text(self):
        if not self.entry:
            return
        tv = self.entry[0]
        ed, self.edit, self.entry = self.edit, None, None
        self.fixed.remove(tv)
        it = ed["item"]
        it.pop("_pre", None)
        it.pop("_at", None)
        text = it["text"].rstrip()
        if ed["new"]:
            if text.strip():
                it["text"] = text
                self._push()
                self.items.append(it)
        elif not text.strip():                  # an old text emptied: it goes
            self.hist.append(ed["snap"])
            self.redo = []
            self.items.remove(it)
            self.sel_item = None
        else:
            it["text"] = text
            if text != ed["orig"]:
                self.hist.append(ed["snap"])
                self.redo = []
        self.area.queue_draw()

    _cancel_text = _commit_text

    def _delete_selected(self):
        if self.sel_item is not None and self.sel_item in self.items:
            self._push()
            self.items.remove(self.sel_item)
            self.sel_item = None
            self.area.queue_draw()

    def _key(self, _w, ev):
        if isinstance(self.get_focus(), Gtk.Entry):
            return False                        # typing a colour code, a size or the name of a font
        if ev.keyval in (Gdk.KEY_Control_L, Gdk.KEY_Control_R):
            self._set_ctrl(True)
            return False
        if ev.keyval in (Gdk.KEY_Alt_L, Gdk.KEY_Alt_R, Gdk.KEY_Meta_L, Gdk.KEY_Meta_R):
            self._set_alt(True)
            return False
        ctrl = ev.state & Gdk.ModifierType.CONTROL_MASK
        shift = ev.state & Gdk.ModifierType.SHIFT_MASK
        if ev.keyval == Gdk.KEY_Escape:
            if self.entry:
                self._commit_text()
            elif self.card.get_visible() and any(r.get_visible() and r.get_reveal_child() for r in (
                    self.picker_rev, self.outline_picker_rev, self.font_rev)):
                self._one_list(None)            # a list of the card closes before the picture is given up
            else:
                self.finish()
            return True
        if self.entry:
            if ctrl and ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                self._commit_text()
                return True
            return False                    # typing into the text box
        if ctrl and ev.keyval in (Gdk.KEY_z, Gdk.KEY_Z):
            self._redo() if shift else self._undo()
            return True
        if ctrl and ev.keyval in (Gdk.KEY_y, Gdk.KEY_Y):
            self._redo()
            return True
        if ctrl and ev.keyval in (Gdk.KEY_a, Gdk.KEY_A):
            self._use_pixels(self.frozen)
            self.sel = [0, 0, self.W, self.H]
            self.avoid = None
            self.items, self.hist, self.redo = [], [], []
            self._place_toolbar()
            self.area.queue_draw()
            return True
        if ctrl and ev.keyval in (Gdk.KEY_q, Gdk.KEY_Q):
            self.finish()
            return True
        if ctrl and ev.keyval in (Gdk.KEY_s, Gdk.KEY_S):
            self._save()
            return True
        if ev.keyval in (Gdk.KEY_Delete, Gdk.KEY_BackSpace):
            self._delete_selected()
            return True
        if ev.keyval in (Gdk.KEY_bracketright, Gdk.KEY_bracketleft) and self.sel_item is not None:
            self._layer_move(self.sel_item, 1 if ev.keyval == Gdk.KEY_bracketright else -1)
            return True
        if ev.keyval == Gdk.KEY_F1:
            self._toggle_hint()
            return True
        if ev.keyval == Gdk.KEY_space:
            self.show_card = not self.show_card
            self._place_toolbar()
            return True
        if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) or (
                ctrl and ev.keyval in (Gdk.KEY_c, Gdk.KEY_C)):
            self._copy()
            return True
        return False

    # ----------------------------------------------------------- drawing
    def _paint_item(self, cr, it, base):
        k = it["kind"]
        if it.get("hidden"):
            return
        alpha = it.get("alpha", 1.0)
        if k == "marker":                    # highlighter: multiplies, so text stays readable
            cr.push_group()
            self._paint_shape(cr, it, base)
            cr.pop_group_to_source()
            cr.set_operator(cairo.OPERATOR_MULTIPLY)
            cr.paint_with_alpha(alpha)
            cr.set_operator(cairo.OPERATOR_OVER)
        elif alpha < 0.999 and k != "pixelate":
            cr.push_group()
            self._paint_shape(cr, it, base)
            cr.pop_group_to_source()
            cr.paint_with_alpha(alpha)
        else:
            self._paint_shape(cr, it, base)

    def _paint_shape(self, cr, it, base):
        r, g, b = _rgb(it["color"])
        k, s, pts = it["kind"], it["size"], it["pts"]
        cr.save()
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_source_rgb(r, g, b)
        style = it.get("style", "solid")
        if k == "line" and len(pts) >= 2:
            cr.move_to(*pts[0])
            cr.line_to(*pts[-1])
            strokes.stroke(cr, style, s, (r, g, b))
        elif k == "arrow" and len(pts) >= 2:
            (x0, y0), (x1, y1) = pts[0], pts[-1]
            ang = math.atan2(y1 - y0, x1 - x0)
            head = 8 + s * 2.5
            back = head * 0.6
            if style in strokes.STAMPS:             # keep the last picture off the head
                back = head + strokes.stamp_size(s) * 0.4
            back = min(back, math.hypot(x1 - x0, y1 - y0))
            cr.move_to(x0, y0)
            cr.line_to(x1 - math.cos(ang) * back, y1 - math.sin(ang) * back)
            strokes.stroke(cr, style, s, (r, g, b))
            cr.set_source_rgb(r, g, b)
            cr.move_to(x1, y1)
            for da in (math.pi * 0.86, -math.pi * 0.86):
                cr.line_to(x1 + math.cos(ang + da) * head, y1 + math.sin(ang + da) * head)
            cr.close_path()
            cr.fill()
        elif k == "rect" and len(pts) >= 2:
            (x0, y0), (x1, y1) = pts[0], pts[-1]
            cr.rectangle(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
            strokes.stroke(cr, style, s, (r, g, b), closed=True)
        elif k == "box" and len(pts) >= 2:
            (x0, y0), (x1, y1) = pts[0], pts[-1]
            cr.rectangle(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
            cr.fill()
        elif k in ("ellipse", "disc") and len(pts) >= 2:
            (x0, y0), (x1, y1) = pts[0], pts[-1]
            rx, ry = abs(x1 - x0) / 2, abs(y1 - y0) / 2
            if rx > 0 and ry > 0:
                cr.save()
                cr.translate((x0 + x1) / 2, (y0 + y1) / 2)
                cr.scale(rx, ry)
                cr.arc(0, 0, 1, 0, 2 * math.pi)
                cr.restore()
                if k == "disc":
                    cr.fill()
                else:
                    strokes.stroke(cr, style, s, (r, g, b), closed=True)
        elif k == "pen" and len(pts) >= 2:
            cr.move_to(*pts[0])
            for p in pts[1:]:
                cr.line_to(*p)
            strokes.stroke(cr, style, s, (r, g, b))
        elif k == "marker" and len(pts) >= 2 and it.get("mode") == "shape":
            (x0, y0), (x1, y1) = pts[0], pts[-1]
            squircle(cr, min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0), min(6, abs(x1 - x0) / 2, abs(y1 - y0) / 2))
            cr.fill()
        elif k == "marker" and len(pts) >= 2:
            cr.set_line_width(s * 3.5)
            cr.move_to(*pts[0])
            for p in pts[1:]:
                cr.line_to(*p)
            cr.stroke()
        elif k == "number":
            x, y = pts[0]
            rad = 8 + s * 1.3
            cr.arc(x, y, rad, 0, 2 * math.pi)
            cr.fill()
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            cr.set_source_rgb(*((0, 0, 0) if lum > 0.6 else (1, 1, 1)))
            lay = PangoCairo.create_layout(cr)
            lay.set_font_description(Pango.FontDescription("Sans Bold %d" % max(6, rad * 0.85)))
            lay.set_text(str(it["n"]), -1)
            tw, th = lay.get_pixel_size()
            cr.move_to(x - tw / 2, y - th / 2)
            PangoCairo.show_layout(cr, lay)
        elif k == "text":
            x, y = _text_origin(it)
            lay = _text_layout(cr, it)
            cr.move_to(x, y)
            PangoCairo.layout_path(cr, lay)
            if it.get("outline", True):
                cr.set_source_rgba(*_outline_rgb(it), 0.9)
                cr.set_line_width(textstyle.outline_width(it))
                cr.stroke_preserve()
            cr.set_source_rgb(r, g, b)
            cr.fill()
            if self.edit and self.edit["item"] is it:
                self._edit_marks(cr, it, lay, x, y)
        elif k == "pixelate" and len(pts) >= 2:
            (x0, y0), (x1, y1) = pts[0], pts[-1]
            x, y = min(x0, x1), min(y0, y1)
            w, h = abs(x1 - x0), abs(y1 - y0)
            if w >= 2 and h >= 2:
                blk = 4 + s * 1.2
                sw, sh = max(1, int(w / blk)), max(1, int(h / blk))
                small = cairo.ImageSurface(cairo.FORMAT_ARGB32, sw, sh)
                sc = cairo.Context(small)
                sc.scale(sw / w, sh / h)
                sc.translate(-x, -y)
                sc.set_source_surface(base, 0, 0)
                sc.get_source().set_filter(cairo.FILTER_BILINEAR)
                sc.paint()
                cr.rectangle(x, y, w, h)
                cr.clip()
                cr.translate(x, y)
                cr.scale(w / sw, h / sh)
                cr.set_source_surface(small, 0, 0)
                cr.get_source().set_filter(cairo.FILTER_NEAREST)
                cr.paint()
        cr.restore()

    def _base(self):
        """The frozen screen as a logical-pixel surface (scaled when HiDPI)."""
        if self.sc == 1:
            return self.surface
        if not hasattr(self, "_base_s"):
            s = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.W, self.H)
            c = cairo.Context(s)
            c.scale(1.0 / self.sc, 1.0 / self.sc)
            c.set_source_surface(self.surface, 0, 0)
            c.paint()
            self._base_s = s
        return self._base_s

    def _draw(self, _w, cr):
        self._draw_inner(cr)
        self._paint_toast(cr)
        return True

    def _flash(self, text, ms=1400):
        """A short message drawn over the picture, gone after a moment."""
        self._toast = text
        self._toast_id = getattr(self, "_toast_id", 0) + 1
        mine = self._toast_id

        def off():
            if self._toast_id == mine:
                self._toast = None
                self.area.queue_draw()
            return False
        GLib.timeout_add(ms, off)
        self.area.queue_draw()

    def _paint_toast(self, cr):
        text = getattr(self, "_toast", None)
        if not text:
            return
        aw, ah = self.area.get_allocated_width(), self.area.get_allocated_height()
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Sans Bold 15"))
        lay.set_text("✓  " + text, -1)
        tw, th = lay.get_pixel_size()
        w, h = tw + 44, th + 24
        x, y = (aw - w) / 2, ah * 0.1
        squircle(cr, x, y, w, h, 16)
        cr.set_source_rgba(0.08, 0.08, 0.1, 0.88)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.22)
        cr.set_line_width(1)
        cr.stroke()
        cr.move_to(x + 22, y + 12)
        cr.set_source_rgb(1, 1, 1)
        PangoCairo.show_layout(cr, lay)

    def _sel_path(self, cr, grow=0.0):
        x, y, w, h = self.sel
        if self.radius:
            squircle(cr, x + grow, y + grow, w - 2 * grow, h - 2 * grow, self.radius)
        else:
            cr.rectangle(x + grow, y + grow, w - 2 * grow, h - 2 * grow)

    def _draw_inner(self, cr):
        self.layer_list.refresh()
        base = self._base()
        cr.set_source_surface(base, 0, 0)
        cr.paint()
        if not self.sel:
            cr.set_source_rgba(0, 0, 0, 0.35)
            cr.paint()
            self._draw_window_pick(cr)
            self._hint(cr)
            return True
        x, y, w, h = self.sel
        cr.save()
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        self._sel_path(cr)                  # squircle() starts a new path, so the outer box comes second
        cr.rectangle(0, 0, self.W, self.H)
        cr.set_source_rgba(0, 0, 0, 0.5)
        cr.fill()
        cr.restore()
        cr.save()
        self._sel_path(cr)
        cr.clip()
        for it in self._live():
            self._paint_item(cr, it, base)
        if self.sel_item is not None:
            self._outline(cr, self.sel_item)
        cr.restore()
        self._sel_path(cr, 0.5)
        cr.set_source_rgba(*ACCENT, 1)
        cr.set_line_width(1.5)
        cr.stroke()
        if self.tool == "select" and not (self.drag and self.drag[0] == "new"):
            self._handles(cr)
        self._draw_shape_controls(cr)
        self._draw_window_pick(cr)
        self._size_label(cr)
        return True

    def _outline(self, cr, it):
        x0, y0, x1, y1 = bbox(it)
        cr.save()
        cr.set_dash([5, 4])
        cr.set_line_width(1.3)
        cr.rectangle(x0, y0, x1 - x0, y1 - y0)
        cr.set_source_rgba(1, 1, 1, 0.95)
        cr.stroke_preserve()
        cr.set_dash([5, 4], 4.5)
        cr.set_source_rgba(0.04, 0.4, 0.9, 0.95)
        cr.stroke()
        cr.restore()

    def _handles(self, cr):
        x, y, w, h = self.sel
        for hx, hy in ((x, y), (x + w / 2, y), (x + w, y), (x, y + h / 2), (x + w, y + h / 2),
                       (x, y + h), (x + w / 2, y + h), (x + w, y + h)):
            cr.arc(hx, hy, HANDLE / 2 + 1, 0, 2 * math.pi)
            cr.set_source_rgb(1, 1, 1)
            cr.fill_preserve()
            cr.set_source_rgba(*ACCENT, 1)
            cr.set_line_width(1.5)
            cr.stroke()

    def _size_label(self, cr):
        x, y, w, h = self.sel
        text = "%d × %d" % (round(w * self.sc), round(h * self.sc))
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Sans 9"))
        lay.set_text(text, -1)
        tw, th = lay.get_pixel_size()
        lx, ly = x, y - th - 10
        b = self.bar.get_allocation()
        if ly < 2 or self.bar.get_visible() and self._overlap(self._visible((b.x, b.y), (b.width, b.height)), (lx, ly, tw + 12, th + 6)):
            ly = y + 4                                  # over the top of the screen, or under the toolbar: inside
            lx = x + 4
        squircle(cr, lx, ly, tw + 12, th + 6, 7)
        cr.set_source_rgba(0, 0, 0, 0.7)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(lx + 6, ly + 3)
        PangoCairo.show_layout(cr, lay)

    def _hint(self, cr):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Sans 13"))
        lay.set_text(tr("Drag to select an area  ·  Alt+click a window  ·  Ctrl+A for the whole screen  ·  Esc to cancel"), -1)
        tw, th = lay.get_pixel_size()
        X, Y, W, H = self._screen()
        x, y = X + (W - tw) / 2, Y + H * 0.08
        squircle(cr, x - 16, y - 8, tw + 32, th + 16, 12)
        cr.set_source_rgba(0, 0, 0, 0.7)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(x, y)
        PangoCairo.show_layout(cr, lay)

    # ------------------------------------------------------------ output
    def _result(self):
        """The selection with the drawings, as a pixbuf at full resolution."""
        if not self.sel:
            return None
        x, y, w, h = self.sel
        sc = self.sc
        pw, ph = max(1, round(w * sc)), max(1, round(h * sc))
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, pw, ph)
        cr = cairo.Context(surf)
        if self.radius:                                   # squircle corners, transparent outside
            squircle(cr, 0, 0, pw, ph, self.radius * sc)
            cr.clip()
        cr.set_source_surface(self.surface, -x * sc, -y * sc)
        cr.paint()
        cr.scale(sc, sc)
        cr.translate(-x, -y)
        base = self._base()
        for it in self.items:
            self._paint_item(cr, it, base)
        return Gdk.pixbuf_get_from_surface(surf, 0, 0, pw, ph)

    def _copy(self):
        self._commit_text()
        pix = self._result()
        if pix is None:
            return
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_image(pix)
        clip.store()
        self._flash(tr("Image copied to the clipboard"))
        be.spawn(["notify-send", "-a", "GlassDeck", "-i", "camera-photo",
                  tr("Screenshot copied"), tr("Copied to the clipboard")])

    def _save(self):
        self._commit_text()
        pix = self._result()
        if pix is None:
            return
        path = be.Screenshot.new_path()
        try:
            pix.savev(path, "png", [], [])
        except GLib.Error:
            return
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_image(pix)
        clip.store()
        be.spawn(["notify-send", "-a", "GlassDeck", "-i", path, tr("Screenshot saved"),
                  os.path.basename(path) + tr(" · copied to the clipboard")])
        self._flash(tr("Saved") + " · " + os.path.basename(path))      # stays open: save as many as you like

    def _source(self):
        """The selection without drawings, and the drawings moved to match: what
        the editor needs to keep the layers editable."""
        x, y, w, h = self.sel
        sc = self.sc
        clean = self.pix.new_subpixbuf(round(x * sc), round(y * sc),
                                       max(1, min(round(w * sc), self.pix.get_width() - round(x * sc))),
                                       max(1, min(round(h * sc), self.pix.get_height() - round(y * sc)))).copy()
        items = copy.deepcopy(self.items)
        for it in items:
            it["pts"] = [(px - x, py - y) for px, py in it["pts"]]
        return clean, items

    def _open_editor(self):
        self._commit_text()
        if not self.sel:
            return
        from . import editor
        clean, items = self._source()
        app, sc, rad = self.app, self.sc, self.radius
        self.finish()
        GLib.idle_add(lambda: (editor.open_editor(app, clean, sc, items, rad), False)[1])

    def _pin(self):
        self._commit_text()
        pix = self._result()
        if pix is None:
            return
        pos = (round(self.sel[0]), round(self.sel[1]))
        source = self._source() + (self.app,)
        rad, sc, corner = self.radius * self.sc, self.sc, self.radius
        self.finish()
        GLib.idle_add(lambda: (Pinned(pix, sc, pos, rad, source, corner), False)[1])

    def finish(self):
        if self._closed:
            return
        self._closed = True
        try:
            self._seat.ungrab()
        except AttributeError:
            pass
        cb = self.on_close
        self.destroy()
        if cb:
            GLib.idle_add(lambda: (cb(), False)[1])


class Pinned(Gtk.Window):
    """A screenshot left floating on top: drag to move, scroll to resize,
    right-click for the menu, double-click or Esc to close. Any number can be
    pinned at once."""

    def __init__(self, pixbuf, scale, pos, radius=0, source=None, corner=0):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        release_on_destroy(self)
        self.pix, self.zoom, self.radius = pixbuf, 1.0 / scale, radius
        self.sc, self.source, self.corner = scale, source, corner
        self.on_top = True
        self.see_through = pixbuf.get_has_alpha() and pixbuf.get_pixels()[3] == 0   # its corner
        vis = Gdk.Screen.get_default().get_rgba_visual()
        if vis is not None:
            self.set_visual(vis)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_title("GlassDeck pin")
        self.set_app_paintable(True)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK
                        | Gdk.EventMask.KEY_PRESS_MASK)
        self.surface = Gdk.cairo_surface_create_from_pixbuf(pixbuf, 1, None)
        self._size()
        n = len(_pins) % 8                      # don't stack new pins exactly on old ones
        self.move(pos[0] + n * 18, pos[1] + n * 18)
        self.connect("draw", self._draw)
        self.connect("button-press-event", self._press)
        self.connect("scroll-event", self._scroll)
        self.connect("key-press-event", self._key)
        self.connect("destroy", lambda *_: _pins.remove(self) if self in _pins else None)
        _pins.append(self)
        self.show_all()

    def _size(self):
        w = max(40, int(self.pix.get_width() * self.zoom))
        h = max(40, int(self.pix.get_height() * self.zoom))
        self.set_default_size(w, h)
        self.resize(w, h)

    def _draw(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        cr.scale(self.zoom, self.zoom)
        cr.set_source_surface(self.surface, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_BEST)
        cr.paint()
        cr.identity_matrix()
        W, H = self.get_allocated_width(), self.get_allocated_height()
        if self.radius:
            squircle(cr, 0.5, 0.5, W - 1, H - 1, self.radius * self.zoom)
        elif self.see_through:
            return True             # rounded or transparent picture: no square frame around it
        else:
            cr.rectangle(0.5, 0.5, W - 1, H - 1)
        cr.set_source_rgba(*ACCENT, 0.9 if self.on_top else 0.35)
        cr.set_line_width(1)
        cr.stroke()
        return True

    def menu(self):
        m = Gtk.Menu()

        def item(text, fn):
            mi = Gtk.MenuItem(label=text)
            mi.connect("activate", lambda *_: fn())
            m.append(mi)

        def sep():
            m.append(Gtk.SeparatorMenuItem())
        item(tr("Copy"), self._copy)
        item(tr("Save"), self._save)
        item(tr("Save as…"), self._save_as)
        if self.source:
            item(tr("Open in editor"), self._edit)
        sep()
        item(tr("Unpin (normal window)") if self.on_top else tr("Keep on top"), self._toggle_top)
        item(tr("Hide (to the taskbar)"), self._hide)
        sep()
        item(tr("Close"), self.destroy)
        if len(_pins) > 1:
            item(tr("Close all pinned pictures"), lambda: [p.destroy() for p in list(_pins)])
        m.show_all()
        return m

    def _copy(self):
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_image(self.pix)
        clip.store()

    def _save(self):
        path = be.Screenshot.new_path()
        try:
            self.pix.savev(path, "png", [], [])
        except GLib.Error:
            return
        be.spawn(["notify-send", "-a", "GlassDeck", "-i", path, tr("Screenshot saved"),
                  os.path.basename(path)])

    def _save_as(self):
        save_as(self, self.pix)

    def _edit(self):
        from . import editor
        clean, items, app = self.source
        editor.open_editor(app, clean, self.sc, copy.deepcopy(items), self.corner)

    def _toggle_top(self):
        self.on_top = not self.on_top
        self.set_keep_above(self.on_top)
        self.set_skip_taskbar_hint(self.on_top)
        self.queue_draw()

    def _hide(self):
        self.set_skip_taskbar_hint(False)       # so it can be brought back
        self.iconify()

    def _press(self, _w, ev):
        if ev.button == 1 and ev.type == Gdk.EventType._2BUTTON_PRESS:
            self.destroy()
        elif ev.button == 1:
            self.begin_move_drag(1, int(ev.x_root), int(ev.y_root), ev.time)
        elif ev.button == 3:
            self._menu = self.menu()
            self._menu.popup_at_pointer(ev)
        return True

    def _scroll(self, _w, ev):
        if ev.direction == Gdk.ScrollDirection.UP:
            self.zoom *= 1.1
        elif ev.direction == Gdk.ScrollDirection.DOWN:
            self.zoom /= 1.1
        self.zoom = min(max(self.zoom, 0.1), 5.0)
        self._size()
        self.queue_draw()
        return True

    def _key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.destroy()
        return True


def save_as(parent, pix):
    """Ask where to put pix. -> True when it was written."""
    dlg = Gtk.FileChooserDialog(title=tr("Save as…"), transient_for=parent,
                                action=Gtk.FileChooserAction.SAVE)
    dlg.add_buttons(tr("Cancel"), Gtk.ResponseType.CANCEL, tr("Save"), Gtk.ResponseType.OK)
    dlg.set_do_overwrite_confirmation(True)
    dlg.set_keep_above(True)
    start = be.Screenshot.new_path()
    dlg.set_current_folder(os.path.dirname(start))
    dlg.set_current_name(os.path.basename(start))
    ok = False
    if dlg.run() == Gtk.ResponseType.OK:
        path = dlg.get_filename()
        kind = "jpeg" if path.lower().endswith((".jpg", ".jpeg")) else "png"
        if kind == "png" and not path.lower().endswith(".png"):
            path += ".png"
        try:
            pix.savev(path, kind, [], [])
            ok = True
        except GLib.Error as err:
            be.spawn(["notify-send", "-a", "GlassDeck", tr("Couldn't save the picture"), str(err)])
    dlg.destroy()
    return ok


def grab_root():
    """The whole screen, asked from the X server itself: after a change of the display scale GTK keeps the old
    size of the root window for good, and the picture would only be a corner of the screen."""
    try:
        from Xlib import X, display
        d = display.Display()
        try:
            root = d.screen().root
            size = root.get_geometry()
            w, h = size.width, size.height
            data = bytearray(root.get_image(0, 0, w, h, X.ZPixmap, 0xffffffff).data)
        finally:
            d.close()
        return Gdk.pixbuf_get_from_surface(
            cairo.ImageSurface.create_for_data(data, cairo.FORMAT_RGB24, w, h, w * 4), 0, 0, w, h)
    except Exception:           # no Xlib, or a screen that is not 32 bits a pixel
        return None


def grab_screen():
    """The whole screen as (pixbuf, scale), or (None, 1)."""
    screen = Gdk.Screen.get_default()
    root = screen.get_root_window()
    sc = 1
    mon = Gdk.Display.get_default().get_primary_monitor()
    if mon is not None:
        sc = mon.get_scale_factor()
    w, h = root.get_width(), root.get_height()
    pix = None
    if (w, h) != (screen.get_width(), screen.get_height()):
        pix = grab_root()
        w, h = screen.get_width(), screen.get_height()
    return pix or Gdk.pixbuf_get_from_window(root, 0, 0, w, h), sc


def start(app, on_close=None):
    """Freeze the screen and open the editor. False when nothing could be captured."""
    pix, sc = grab_screen()
    if pix is None:
        return False
    win = Snip(app, pix, sc, on_close)
    win.window_frames = be.X11Windows.frames()
    win.windows = [[v // sc for v in frame[:4]] for frame in win.window_frames]
    win.move(0, 0)
    win.show_all()
    win._sync_tools()      # show_all() revealed the parts only some tools use
    win.bar.hide()
    win.card.hide()
    win.tips.hide()
    return win
