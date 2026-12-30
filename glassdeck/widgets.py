"""Small building blocks that mimic macOS Control Center controls."""
import math

import weakref

import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk, Pango

from .i18n import tr


# ------------------------------------------------------------ squircles
# GTK's CSS can only round corners with circular arcs. macOS and iOS use
# "continuous" corners (a squircle): the curve eases into the straight edge
# instead of switching abruptly. Panel and tiles are drawn with this path.
def squircle(cr, x, y, wd, ht, r, n=3.0, k=1.5, steps=16):
    """Rounded rectangle with continuous (superellipse) corners, as a path.
    r is the radius you would give a normal rounded rectangle."""
    s = min(r * k, wd / 2.0, ht / 2.0)
    e = 2.0 / n
    pts = []
    corners = (   # centre of each corner box, then (sign x, sign y), and t direction
        (x + wd - s, y + s, 1, -1, -1), (x + wd - s, y + ht - s, 1, 1, 1),
        (x + s, y + ht - s, -1, 1, -1), (x + s, y + s, -1, -1, 1),
    )
    for cx, cy, sx, sy, d in corners:
        for i in range(steps + 1):
            t = (math.pi / 2) * (i / steps)
            if d < 0:
                t = math.pi / 2 - t
            pts.append((cx + sx * s * math.cos(t) ** e, cy + sy * s * math.sin(t) ** e))
    cr.new_path()
    cr.move_to(*pts[0])
    for p in pts[1:]:
        cr.line_to(*p)
    cr.close_path()


# colours the tiles are drawn with (set by the panel whenever the style changes)
THEME = {"tile": (0.23, 0.23, 0.24, 1), "hover": (0.27, 0.27, 0.28, 1),
         "fg": (1, 1, 1), "accent": (0.04, 0.52, 1, 1), "dark": True, "rim": None}


def _rgba(text):
    c = Gdk.RGBA()
    if not c.parse(text):
        return (0, 0, 0, 1)
    return (c.red, c.green, c.blue, c.alpha)


def set_theme(material, fg, accent, dark, glass=False, liquid=False, inlaid=False):
    THEME["liquid"] = liquid
    THEME["inlaid"] = inlaid
    THEME["rim"] = (1, 1, 1, 0.34 if dark else 0.85) if glass else None
    THEME.update(tile=_rgba(material["tile"]), hover=_rgba(material["tile_hover"]),
                 fg=_rgba(fg)[:3], accent=_rgba(accent), dark=dark)


def _draw_tile(widget, cr):
    """Paints a tile's squircle background; runs before GTK draws the content."""
    wd, ht = widget.get_allocated_width(), widget.get_allocated_height()
    ctx = widget.get_style_context()
    flags = widget.get_state_flags()
    mirror = getattr(widget, "_mirror", None) is not None   # tile whose round icon lights up
    if ctx.has_class("on") and not mirror:
        col = THEME["accent"]
    elif mirror and flags & (Gtk.StateFlags.ACTIVE | Gtk.StateFlags.PRELIGHT):
        col = THEME["hover"]          # same fill pressed or hovered: nothing flashes
    elif isinstance(widget, Gtk.Button) and flags & Gtk.StateFlags.ACTIVE:
        fg = THEME["fg"]
        col = (fg[0], fg[1], fg[2], 0.22)
    elif isinstance(widget, Gtk.Button) and flags & Gtk.StateFlags.PRELIGHT:
        col = THEME["hover"]
    else:
        col = THEME["tile"]
    if THEME.get("liquid"):
        if THEME.get("inlaid"):         # real glass, drawn by Cinnamon: here only what it is tinted with
            if col != THEME["tile"]:
                squircle(cr, 0, 0, wd, ht, 16)
                cr.set_source_rgba(col[0], col[1], col[2], col[3] * (0.80 if col == THEME["accent"] else 0.55))
                cr.fill()
            return False
        return _draw_glass_tile(cr, wd, ht, col)
    if not THEME["dark"] and (mirror or not ctx.has_class("on")):      # a little lift on light panels
        squircle(cr, 0, 1, wd, ht, 16)
        cr.set_source_rgba(0, 0, 0, 0.08)
        cr.fill()
    squircle(cr, 0, 0, wd, ht, 16)
    cr.set_source_rgba(*col)
    cr.fill_preserve()
    fg = THEME["fg"]
    cr.set_source_rgba(*(THEME["rim"] or (fg[0], fg[1], fg[2], 0.06)))
    cr.set_line_width(1)
    cr.stroke()
    return False


def _draw_glass_tile(cr, wd, ht, col):
    """A tile on Liquid Glass: a thin brighter film, lit from the top left like the panel's own edge, with no line round it."""
    dark = THEME["dark"]
    squircle(cr, 0, 0, wd, ht, 16)
    film = cairo.LinearGradient(0, 0, 0, ht)
    film.add_color_stop_rgba(0, col[0], col[1], col[2], min(1, col[3] * 1.25))
    film.add_color_stop_rgba(1, col[0], col[1], col[2], col[3] * 0.85)
    cr.set_source(film)
    cr.fill()
    squircle(cr, 0.6, 0.6, wd - 1.2, ht - 1.2, 15.4)
    edge = cairo.LinearGradient(0, 0, wd * 0.45, ht)
    for at, a in ((0, 0.42), (0.35, 0.09), (0.7, 0.05), (1, 0.24)) if dark else ((0, 0.95), (0.35, 0.40), (0.7, 0.25), (1, 0.65)):
        edge.add_color_stop_rgba(at, 1, 1, 1, a)
    cr.set_source(edge)
    cr.set_line_width(1.1)
    cr.stroke()
    return False


def icon_name(*names):
    """Return the first icon name the current theme knows."""
    theme = Gtk.IconTheme.get_default()
    for n in names:
        # has_icon() ignores loose icons from append_search_path(); lookup finds them
        if theme.has_icon(n) or theme.lookup_icon(n, 16, 0) is not None:
            return n
    return names[-1]


def image(names, size=16):
    if isinstance(names, str):
        names = (names,)
    img = Gtk.Image.new_from_icon_name(icon_name(*names), Gtk.IconSize.MENU)
    img.set_pixel_size(size)
    return img


def label(text="", css=None, xalign=0.0, ellipsize=True, max_chars=None):
    lb = Gtk.Label(label=text, xalign=xalign)
    if ellipsize:
        lb.set_ellipsize(Pango.EllipsizeMode.END)
    if max_chars:
        lb.set_max_width_chars(max_chars)
    if css:
        for c in css.split():
            lb.get_style_context().add_class(c)
    return lb


TILES = weakref.WeakSet()       # every tile there is: on Liquid Glass Cinnamon draws them, and must know where they are


def tiles_in(page):
    """(x, y, width, height) of the tiles in a page, from its corner. Not a tile that is the whole page: it would only
    draw the panel's edge twice."""
    out, whole = [], page.get_allocation()
    for t in list(TILES):
        if t.get_mapped() and (t is page or t.is_ancestor(page)):
            at, wd, ht = t.translate_coordinates(page, 0, 0), t.get_allocated_width(), t.get_allocated_height()
            if at and (wd < whole.width - 4 or ht < whole.height * 0.8):
                out.append((at[0], at[1], wd, ht))
    return sorted(out)


def add_class(widget, *classes):
    ctx = widget.get_style_context()
    for c in classes:
        ctx.add_class(c)
        if c == "tile" and not getattr(widget, "_squircle", False):
            widget._squircle = True
            TILES.add(widget)
            widget.connect("draw", _draw_tile)      # before the default handler
    return widget


def set_class(widget, cls, on):
    ctx = widget.get_style_context()
    (ctx.add_class if on else ctx.remove_class)(cls)
    inner = getattr(widget, "_mirror", None)
    if inner is not None and cls == "on":     # the tile itself stays put, its circle lights up
        set_class(inner, cls, on)


def tile(child, clickable=False, padding=None):
    """A rounded 'glass' module."""
    if clickable:
        w = Gtk.Button()
        w.set_relief(Gtk.ReliefStyle.NONE)
        w.add(child)
    else:
        w = Gtk.Box()
        w.pack_start(child, True, True, 0)
    add_class(w, "tile")
    return w


class CircleToggle(Gtk.Button):
    """Round icon button that turns accent-blue when active (Wi-Fi, BT…)."""

    def __init__(self, icons, on_toggle=None, big=False, size=16):
        super().__init__()
        self.set_relief(Gtk.ReliefStyle.NONE)
        add_class(self, "circle")
        if big:
            add_class(self, "big")
        self.img = image(icons, size)
        self.add(self.img)
        self.active = False
        self._cb = on_toggle
        self.set_valign(Gtk.Align.CENTER)
        self.set_halign(Gtk.Align.CENTER)
        self.connect("clicked", self._clicked)

    def _clicked(self, *_):
        self.set_active(not self.active)
        if self._cb:
            self._cb(self.active)

    def set_active(self, on):
        self.active = bool(on)
        set_class(self, "on", self.active)

    def set_icon(self, names):
        self.img.set_from_icon_name(icon_name(*names), Gtk.IconSize.MENU)


class CircleIcon(Gtk.Box):
    """Decorative round icon (used inside larger click targets)."""

    def __init__(self, icons, size=16, diameter=None):
        super().__init__()
        add_class(self, "circle")
        self.img = image(icons, size)
        self.pack_start(self.img, True, True, 0)
        self.set_valign(Gtk.Align.CENTER)
        self.set_halign(Gtk.Align.CENTER)
        if diameter:
            self.set_size_request(diameter, diameter)

    def set_active(self, on):
        set_class(self, "on", on)

    def set_icon(self, names):
        self.img.set_from_icon_name(icon_name(*names), Gtk.IconSize.MENU)


class ConnRow(Gtk.Box):
    """Wi-Fi / Bluetooth / Airplane row: [●] Title / subtitle   (click → detail)."""

    def __init__(self, icons, title, on_toggle, on_open=None):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        add_class(self, "conn-row")
        self.toggle = CircleToggle(icons, on_toggle)
        self.pack_start(self.toggle, False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        texts.set_valign(Gtk.Align.CENTER)
        self.title = label(title, "title")
        self.sub = label("", "subtitle")
        texts.pack_start(self.title, False, False, 0)
        texts.pack_start(self.sub, False, False, 0)
        if on_open:
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.add(texts)
            btn.connect("clicked", lambda *_: on_open())
            btn.set_tooltip_text(tr("Show %s details") % title)
            self.pack_start(btn, True, True, 0)
        else:
            self.pack_start(texts, True, True, 0)

    def update(self, on, subtitle):
        self.toggle.set_active(on)
        self.sub.set_text(subtitle)


class SliderTile(Gtk.Box):
    """'Display' / 'Sound' module: heading + fat slider with icon inside."""

    def __init__(self, title, icons, on_change, on_icon=None, on_more=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        add_class(self, "tile")
        head = Gtk.Box(spacing=4)
        head.pack_start(label(title, "title"), True, True, 0)
        if on_more:
            more = Gtk.Button()
            more.set_relief(Gtk.ReliefStyle.NONE)
            add_class(more, "icon-btn")
            more.add(image(("go-next-symbolic",), 12))
            more.set_tooltip_text(tr("More %s options") % title)
            more.connect("clicked", lambda *_: on_more())
            head.pack_end(more, False, False, 0)
        self.pack_start(head, False, False, 0)

        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.scale.set_draw_value(False)
        self.scale.set_hexpand(True)
        self._lock = False
        self._cb = on_change
        self.scale.connect("value-changed", self._changed)

        overlay = Gtk.Overlay()
        overlay.add(self.scale)
        self.icon = image(icons, 14)
        add_class(self.icon, "slider-icon")
        self.icon.set_halign(Gtk.Align.START)
        self.icon.set_valign(Gtk.Align.CENTER)
        self.icon.set_margin_start(6)
        overlay.add_overlay(self.icon)
        overlay.set_overlay_pass_through(self.icon, True)
        self._thin = False
        if on_icon:
            # a click on the icon area (left 26px) toggles e.g. mute
            self.scale.connect("button-press-event", self._press, on_icon)
            # thin sliders keep the icon beside the track: catch that click too
            ev = Gtk.EventBox()
            ev.set_visible_window(False)
            ev.add(overlay)
            ev.connect("button-press-event", self._press_beside, on_icon)
            self.pack_start(ev, False, False, 0)
        else:
            self.pack_start(overlay, False, False, 0)

    def set_thin(self, thin):
        """Thin style: slim track with the icon beside it instead of inside."""
        self._thin = bool(thin)
        set_class(self, "thin", self._thin)
        self.scale.set_margin_start(26 if thin else 0)
        self.set_spacing(1 if thin else 7)          # the thin one brings 6 of its own
        self.icon.set_margin_start(2 if thin else 6)

    def _press_beside(self, widget, event, cb):
        if self._thin and event.button == 1 and event.x < 24:
            cb()
            return True
        return False

    def _press(self, widget, event, cb):
        if not self._thin and event.button == 1 and event.x < 26:
            cb()
            return True
        return False

    def _changed(self, scale):
        self._icon_side()
        if not self._lock:
            self._cb(int(scale.get_value()))

    def _icon_side(self):
        # the icon sits on the track (not the fill) when the value is small
        set_class(self, "icon-on-track", self.scale.get_value() < 12)

    def set_value(self, v):
        if self.scale.has_grab():   # don't fight the user while dragging
            return
        self._lock = True
        self.scale.set_value(v)
        self._lock = False
        self._icon_side()

    def set_icon(self, names):
        self.icon.set_from_icon_name(icon_name(*names), Gtk.IconSize.MENU)


class SmallToggleTile(Gtk.Button):
    """Square-ish module with circle icon + caption (Dark Mode, Night Shift…)."""

    def __init__(self, icons, title, on_toggle, vertical=True):
        super().__init__()
        self.set_relief(Gtk.ReliefStyle.NONE)
        add_class(self, "tile")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical
                      else Gtk.Orientation.HORIZONTAL, spacing=6 if vertical else 8)
        # The whole tile is the click target; the circle is decorative.
        self.img_btn = CircleIcon(icons, 16, 28)
        if not vertical:
            self.img_btn.set_halign(Gtk.Align.START)
        box.pack_start(self.img_btn, False, False, 0)
        if vertical:
            add_class(self, "small-tile")
        self.title = label(title, "title" if not vertical else "subtitle",
                           xalign=0.5 if vertical else 0.0)
        if vertical:
            self.title.set_line_wrap(True)
            self.title.set_ellipsize(0)
            self.title.set_justify(Gtk.Justification.CENTER)
            self.title.set_max_width_chars(14)
            self.title.get_style_context().remove_class("subtitle")
            self.title.get_style_context().add_class("small-caption")
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        texts.set_valign(Gtk.Align.CENTER)
        texts.pack_start(self.title, False, False, 0)
        self.sub = None
        if not vertical:
            self.sub = label("", "subtitle")
            texts.pack_start(self.sub, False, False, 0)
        box.pack_start(texts, True, True, 0)
        self.add(box)
        self.active = False
        self._cb = on_toggle
        self.connect("clicked", self._clicked)

    def _clicked(self, *_):
        self.set_active(not self.active)
        if self._cb:
            self._cb(self.active)

    def set_active(self, on, subtitle=None):
        self.active = bool(on)
        self.img_btn.set_active(on)
        if self.sub is not None and subtitle is not None:
            self.sub.set_text(subtitle)


class ActionTile(Gtk.Button):
    """Square module that runs an action (Screenshot, Lock…)."""

    def __init__(self, icons, tooltip, on_click, text=None):
        super().__init__()
        self.set_relief(Gtk.ReliefStyle.NONE)
        add_class(self, "tile")
        self.set_tooltip_text(tooltip)
        add_class(self, "action-tile")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_valign(Gtk.Align.CENTER)
        # like the Wi-Fi / Bluetooth buttons: the tile stays, a round icon lights up inside it
        self._mirror = CircleIcon(icons, 16, 28)
        self.img = self._mirror.img
        box.pack_start(self._mirror, True, True, 0)
        self.text = None
        if text is not None:
            self.text = label(text, "subtitle", xalign=0.5)
            box.pack_start(self.text, False, False, 0)
        self.add(box)
        self.connect("clicked", lambda *_: on_click(self))

    # square: as tall as it is wide (never taller), so a row of them stays compact
    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def do_get_preferred_height_for_width(self, width):
        h = max(40, min(width, 52))
        return h, h

    def do_get_preferred_height(self):
        return 40, 44

    def set_icon(self, names):
        self.img.set_from_icon_name(icon_name(*names), Gtk.IconSize.MENU)


class Segmented(Gtk.Box):
    """macOS segmented control built from linked toggle buttons."""

    def __init__(self, options, current, on_change):
        super().__init__(spacing=2)
        add_class(self, "segmented")
        self.buttons = {}
        self._lock = False
        self._cb = on_change
        for value, text in options:
            b = Gtk.ToggleButton(label=text)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.connect("toggled", self._toggled, value)
            self.pack_start(b, True, True, 0)
            self.buttons[value] = b
        self.set_value(current)

    def _toggled(self, btn, value):
        if self._lock:
            return
        if not btn.get_active():           # keep exactly one selected
            self._lock = True
            btn.set_active(True)
            self._lock = False
            return
        self.set_value(value)
        self._cb(value)

    def set_value(self, value):
        self._lock = True
        for v, b in self.buttons.items():
            b.set_active(v == value)
        self._lock = False


class ListRow(Gtk.Button):
    """Row in a detail page (network, device, output)."""

    def __init__(self, icons, text, on_click, active=False, trailing=None, dim=False,
                 subtitle=None):
        super().__init__()
        self.set_relief(Gtk.ReliefStyle.NONE)
        add_class(self, "flat-row")
        box = Gtk.Box(spacing=10)
        circle = CircleIcon(icons, 14, 26)
        circle.set_active(active)
        box.pack_start(circle, False, False, 0)
        lb = label(text, "title" if active else None)
        if subtitle:
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            texts.set_valign(Gtk.Align.CENTER)
            texts.pack_start(lb, False, False, 0)
            texts.pack_start(label(subtitle, "subtitle"), False, False, 0)
            box.pack_start(texts, True, True, 0)
        else:
            box.pack_start(lb, True, True, 0)
        if trailing:
            box.pack_end(image(trailing, 12), False, False, 0)
        if dim:
            self.set_opacity(0.6)
        box.set_hexpand(True)
        box.set_halign(Gtk.Align.FILL)
        self.add(box)
        self.connect("clicked", lambda *_: on_click())


class SwitchRow(Gtk.Box):
    """[●] Title / subtitle ............ [switch]   (VPN, Ethernet)"""

    def __init__(self, icons, title, subtitle, active, on_toggle, sensitive=True):
        super().__init__(spacing=10)
        self.set_margin_start(8)
        self.set_margin_end(8)
        self.set_margin_top(3)
        self.set_margin_bottom(3)
        self.circle = CircleIcon(icons, 14, 26)
        self.circle.set_active(active)
        self.pack_start(self.circle, False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        texts.set_valign(Gtk.Align.CENTER)
        texts.pack_start(label(title, "title" if active else None), False, False, 0)
        self.sub = label(subtitle or "", "subtitle")
        if subtitle:
            texts.pack_start(self.sub, False, False, 0)
        self.pack_start(texts, True, True, 0)
        self.switch = Gtk.Switch()
        self.switch.set_valign(Gtk.Align.CENTER)
        self.switch.set_active(active)
        self.switch.set_sensitive(sensitive)
        self.switch.connect("state-set", lambda s, st: (on_toggle(st), False)[1])
        self.pack_end(self.switch, False, False, 0)


class AppVolumeRow(Gtk.Box):
    """Per-application volume: [icon] App name / what it plays + small slider."""

    def __init__(self, icon, name, media, volume, muted, on_change, on_mute):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.set_margin_start(8)
        self.set_margin_end(8)
        self.set_margin_top(3)
        self.set_margin_bottom(3)
        head = Gtk.Box(spacing=8)
        self.mute_btn = Gtk.Button()
        self.mute_btn.set_relief(Gtk.ReliefStyle.NONE)
        add_class(self.mute_btn, "icon-btn")
        self.mute_btn.set_tooltip_text(tr("Mute / unmute"))
        self.icon = image((icon + "-symbolic", icon, "applications-multimedia-symbolic",
                           "audio-x-generic-symbolic"), 16)
        self.mute_btn.add(self.icon)
        self.mute_btn.connect("clicked", lambda *_: on_mute())
        head.pack_start(self.mute_btn, False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        texts.set_valign(Gtk.Align.CENTER)
        texts.pack_start(label(name, "title"), False, False, 0)
        if media and media != name:
            texts.pack_start(label(media, "subtitle"), False, False, 0)
        head.pack_start(texts, True, True, 0)
        self.pct = label("", "subtitle", xalign=1.0)
        self.pct.set_width_chars(4)
        head.pack_end(self.pct, False, False, 0)
        self.pack_start(head, False, False, 0)
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.scale.set_draw_value(False)
        add_class(self.scale, "small-scale")
        self._lock = False
        self.scale.connect("value-changed", self._changed, on_change)
        self.pack_start(self.scale, False, False, 0)
        self.update(volume, muted)

    def _changed(self, scale, cb):
        v = int(scale.get_value())
        self.pct.set_text("%d%%" % v)
        if not self._lock:
            cb(v)

    def update(self, volume, muted):
        self.set_opacity(0.55 if muted else 1.0)
        if self.scale.has_grab():
            return
        self._lock = True
        self.scale.set_value(min(volume, 100))
        self._lock = False
        self.pct.set_text("muted" if muted else "%d%%" % volume)
