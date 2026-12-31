"""The screenshot editor window: the capture screen's tools and layers, plus a
backdrop around the picture (colourful, plain or your own image), rounded
corners, a title and a caption."""
import json
import math
import os

import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gio, Gdk, GdkPixbuf, GLib, Gtk, Pango, PangoCairo

from . import backends as be
from . import colorpick
from . import snip
from .i18n import tr
from .widgets import squircle

_editors = []

# id -> (base colour, ((x, y, radius, colour) blobs in 0..1))
ABSTRACT = (
    ("sunset", "#ff7a59", ((0.1, 0.1, 0.8, "#ffb347"), (0.9, 0.3, 0.7, "#ff3d77"), (0.5, 1.0, 0.8, "#8e2de2"))),
    ("ocean", "#1b6dc1", ((0.0, 0.2, 0.8, "#00d2ff"), (1.0, 0.0, 0.7, "#3a47d5"), (0.7, 1.0, 0.9, "#00b09b"))),
    ("candy", "#ff85c0", ((0.1, 0.9, 0.8, "#a18cff"), (0.9, 0.1, 0.8, "#ffd36e"), (0.5, 0.4, 0.5, "#ff5fa2"))),
    ("aurora", "#0f2a4a", ((0.2, 0.1, 0.7, "#12d6a3"), (0.85, 0.5, 0.6, "#7b5cff"), (0.3, 1.0, 0.7, "#0a84ff"))),
    ("mango", "#ffb300", ((0.0, 0.0, 0.8, "#ffe259"), (1.0, 0.8, 0.8, "#ff5e3a"), (0.3, 0.9, 0.5, "#ffa751"))),
    ("grape", "#41156b", ((0.15, 0.2, 0.7, "#c33aff"), (0.9, 0.15, 0.6, "#ff4d8d"), (0.7, 1.0, 0.8, "#2b5cff"))),
    ("forest", "#0b4d3b", ((0.1, 0.0, 0.8, "#a8e063"), (1.0, 0.5, 0.7, "#11998e"), (0.2, 1.0, 0.6, "#38ef7d"))),
    ("peach", "#ffd3c2", ((0.0, 0.6, 0.8, "#ffecd2"), (1.0, 0.0, 0.7, "#fcb69f"), (0.8, 1.0, 0.8, "#c2b6ff"))),
)
PLAIN = (("black", "#141416"), ("gray", "#8e8e93"), ("white", "#ffffff"))
IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
RATIOS = (("auto", None), ("1:1", 1.0), ("4:3", 4 / 3), ("3:2", 3 / 2), ("16:9", 16 / 9),
          ("4:5", 4 / 5), ("3:4", 3 / 4), ("9:16", 9 / 16))


def default_folder():
    pics = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or \
        os.path.expanduser("~/Pictures")
    return os.path.join(pics, "GlassDeck Backgrounds")


class _Overlay:
    """Stands in for the Gtk.Fixed the capture screen puts its text box in."""

    def __init__(self, overlay):
        self.overlay = overlay

    def put(self, widget, x, y):
        widget.set_halign(Gtk.Align.START)
        widget.set_valign(Gtk.Align.START)
        self.move(widget, x, y)
        self.overlay.add_overlay(widget)

    def move(self, widget, x, y):
        widget.set_margin_start(max(0, int(x)))
        widget.set_margin_top(max(0, int(y)))

    def remove(self, widget):
        self.overlay.remove(widget)


class _Event:
    def __init__(self, ev, x, y):
        self.x, self.y = x, y
        self.state = ev.state
        self.type = getattr(ev, "type", None)
        self.button = getattr(ev, "button", 0)


class _Thumb(Gtk.Button):
    """A backdrop choice."""

    def __init__(self, paint, tip, on_click):
        super().__init__()
        self.get_style_context().add_class("snip-btn")
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.set_can_focus(False)
        self.set_size_request(52, 40)
        self.set_tooltip_text(tip)
        self.paint, self.active = paint, False
        self.connect("draw", self._draw)
        self.connect("clicked", lambda *_: on_click())

    def _draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        cr.save()
        squircle(cr, 4, 4, w - 8, h - 8, 8)
        cr.clip()
        cr.translate(4, 4)
        self.paint(cr, w - 8, h - 8)
        cr.restore()
        squircle(cr, 4.5, 4.5, w - 9, h - 9, 8)
        cr.set_source_rgba(1, 1, 1, 0.25)
        cr.set_line_width(1)
        cr.stroke()
        if self.active:
            squircle(cr, 1.5, 1.5, w - 3, h - 3, 10)
            cr.set_source_rgba(*snip.ACCENT, 1)
            cr.set_line_width(2.5)
            cr.stroke()
        return True


def _corners_extension():
    """True when Cinnamon rounds window corners itself (MacMint's Rounded Corners extension)."""
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup("org.cinnamon", True) is None:
        return False
    return any(x.lstrip("!").startswith("RoundedCorners@")
               for x in Gio.Settings(schema_id="org.cinnamon").get_strv("enabled-extensions"))


def round_window(win, radius):
    """Give a window the same corners as every other window.

    With MacMint's extension at work, all four corners (and the shadow) are its job. It leaves
    GlassDeck's own panels alone by class, so this window takes a class of its own to be rounded.
    Without it, the window paints its rounded bottom corners itself."""
    if radius and _corners_extension():
        win.set_wmclass("glassdeck-editor", "Glassdeck-editor")
        radius = 0
    win.round_bottom = radius
    vis = Gdk.Screen.get_default().get_rgba_visual()
    if vis is not None:
        win.set_visual(vis)
    win.set_app_paintable(True)
    win.connect("draw", _paint_round)
    win.connect("window-state-event", lambda *_: win.queue_draw())


def _paint_round(win, cr):
    w, h = win.get_allocated_width(), win.get_allocated_height()
    gw = win.get_window()
    state = gw.get_state() if gw else 0
    r = 0 if state & (Gdk.WindowState.MAXIMIZED | Gdk.WindowState.FULLSCREEN
                      | Gdk.WindowState.TILED) else win.round_bottom
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.set_source_rgba(0, 0, 0, 0)
    cr.paint()
    cr.set_operator(cairo.OPERATOR_OVER)
    cr.new_path()
    cr.move_to(0, 0)
    cr.line_to(w, 0)
    if r:
        cr.arc(w - r, h - r, r, 0, math.pi / 2)
        cr.arc(r, h - r, r, math.pi / 2, math.pi)
    else:
        cr.line_to(w, h)
        cr.line_to(0, h)
    cr.close_path()
    cr.set_source_rgb(0x20 / 255, 0x20 / 255, 0x24 / 255)
    cr.fill()
    return False


class Editor(snip.Snip):
    def __init__(self, app, pixbuf, scale, items, corner=0):
        super().__init__(app, pixbuf, scale, None, wtype=Gtk.WindowType.TOPLEVEL)
        self.set_keep_above(False)
        self.set_decorated(True)
        self.set_title(tr("GlassDeck Editor"))
        self.set_icon_name("glassdeck")
        self.items = items
        self.sel = [0, 0, self.W, self.H]
        self.layers, self.tool, self.show_hint, self.radius = True, "pick", False, 0
        self.saved = True
        self.pad_x = self._get("snip_pad_x", 64)
        self.pad_y = self._get("snip_pad_y", 64)
        self.pad_l = self.pad_r = self.pad_x            # each edge of the backdrop on its own
        self.pad_t = self.pad_b = self.pad_y
        self.line_gap = self._get("snip_line_gap", 4)
        self.zoom_mul, self.pan = 1.0, [0.0, 0.0]
        self._fit_lock = None
        self.edge = None
        self.sliders = {}
        self._last = {"pad_x": self.pad_x, "pad_y": self.pad_y}      # what each margin slider showed last
        self.ratio = self._get("snip_ratio", "auto")
        self.img_round = bool(corner) or self._get("snip_img_round", True)
        self.shadow = self._get("snip_shadow", True)
        self.shadow_size = self._get("snip_shadow_size", 10)
        self.shadow_alpha = self._get("snip_shadow_alpha", 35)
        self.img_radius = corner or self._get("snip_img_radius", 16)
        self.bg_radius = self._get("snip_bg_radius", 0)
        self.use_bg = self._get("snip_use_bg", True)
        self.dark_picture = self._is_dark(pixbuf)
        self.bg = self._get("snip_bg", "sunset")
        self.bg_color = self._get("snip_bg_color", "#2f6fed")
        self.folders = list(self._get("snip_bg_folders", [])) or self._first_folders()
        self.gallery = None
        self.bg_image = self._get("snip_bg_image", "")
        self.title_text, self.caption_text = "", ""
        self._bg_cache = {}
        self.view = (1.0, 0.0, 0.0)             # zoom, x, y of the backdrop on the canvas
        self._lay_out()
        self._sync_tools()
        self.connect("delete-event", self._ask_close)
        self.connect("destroy", lambda *_: _editors.remove(self) if self in _editors else None)
        _editors.append(self)

    @staticmethod
    def _macmint_radius():
        """The window corner radius MacMint is set to (0 if it is not in use)."""
        try:
            with open(os.path.expanduser("~/.config/macmint/config.json")) as f:
                return max(0, min(48, int(json.load(f).get("corner_radius", 0))))
        except (OSError, ValueError, TypeError, AttributeError):
            return 0

    @staticmethod
    def _is_dark(pix):
        """True for a screenshot that is mostly black."""
        n, stride, data = pix.get_n_channels(), pix.get_rowstride(), pix.get_pixels()
        w, h = pix.get_width(), pix.get_height()
        total = count = 0
        for y in range(0, h, max(1, h // 40)):
            row = y * stride
            for x in range(0, w, max(1, w // 40)):
                i = row + x * n
                total += 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2]
                count += 1
        return count > 0 and total / count < 45

    def _get(self, key, fallback):
        try:
            return self.cfg[key]
        except (TypeError, KeyError):
            return fallback

    def _set(self, key, value):
        if self.cfg is not None:
            self.cfg.set(key, value)

    # ------------------------------------------------------------- layout
    def _lay_out(self):
        for child in (self.bar, self.card, self.tips, self.area):
            self.fixed.remove(child)
        self.remove(self.fixed)
        help_btn = [b for b in self.bar.inner.get_children() if getattr(b, "kind", "") == "help"]
        for w in help_btn + [self.tool_btns["select"], self.layer_chip, self.round_chip, self.editor_chip]:
            w.set_no_show_all(True)
            w.hide()

        self.area = Gtk.DrawingArea()
        self.area.set_size_request(420, 320)
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                             | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK)
        self.area.connect("draw", self._draw)
        self.area.connect("button-press-event", self._press)
        self.area.connect("button-release-event", self._release)
        self.area.connect("motion-notify-event", self._motion)
        self.area.connect("scroll-event", self._scroll)
        overlay = Gtk.Overlay()
        overlay.add(self.area)
        self.fixed = _Overlay(overlay)

        side = Gtk.ScrolledWindow()
        side.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        side.add(self._backdrop_panel())
        save = Gtk.Button(label=tr("Save as…"))
        save.get_style_context().add_class("bg-text")
        save.set_margin_start(14)
        save.set_margin_end(14)
        save.set_margin_bottom(12)
        save.set_margin_top(6)
        save.connect("clicked", lambda *_: self._save_as())
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        left.pack_start(side, True, True, 0)
        left.pack_end(save, False, False, 0)
        tools = Gtk.ScrolledWindow()
        tools.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.card.set_valign(Gtk.Align.START)
        tools.add(self.card)

        mid = Gtk.Box()
        mid.pack_start(left, False, False, 0)
        mid.pack_start(overlay, True, True, 0)
        mid.pack_start(tools, False, False, 0)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.get_style_context().add_class("snip-editor")
        self.bar.set_halign(Gtk.Align.CENTER)
        outer.pack_start(self.bar, False, False, 0)
        outer.pack_start(mid, True, True, 0)
        self.add(outer)
        self.get_style_context().add_class("snip-editor-window")
        round_window(self, self._macmint_radius())

        if "editor" not in snip._styled:
            snip._styled.add("editor")
            css = Gtk.CssProvider()
            css.load_from_data(b"""
            .snip-editor-window { background-color: transparent; }
            .snip-editor { background-color: transparent; }
            .snip-editor label { color: rgba(255,255,255,0.85); }
            .snip-editor entry { background: #303036; color: white; border: 1px solid #48484f;
                                 border-radius: 8px; padding: 4px 8px; }
            .snip-editor .bg-field { background: #303036; border: 1px solid #48484f; border-radius: 8px; }
            .snip-editor .bg-field textview, .snip-editor .bg-field text { background: #303036; color: white; }
            .snip-editor button.bg-text { background: #34343a; color: white; border: none;
                                 border-radius: 8px; padding: 5px 10px; box-shadow: none; text-shadow: none; }
            .snip-editor button.bg-text:hover { background: #404048; }
            .snip-editor button.bg-text.on, .gallery button.bg-text.on { background: #0a84ff; }
            .gallery { background-color: transparent; }
            .gallery label { color: rgba(255,255,255,0.8); }
            .gallery list, .gallery flowbox { background-color: #28282d; border-radius: 12px; }
            .gallery row { padding: 8px 10px; border-radius: 8px; }
            .gallery row:selected { background-color: #45454d; }
            .gallery flowboxchild { padding: 6px; border-radius: 10px; }
            .gallery flowboxchild:selected, .gallery flowboxchild:hover { background-color: #0a84ff; }
            .gallery button.bg-text { background: #34343a; color: white; border: none;
                                 border-radius: 8px; padding: 5px 14px; box-shadow: none; text-shadow: none; }
        """)
            Gtk.StyleContext.add_provider_for_screen(
                Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 30)

        mon = Gdk.Display.get_default().get_primary_monitor() or Gdk.Display.get_default().get_monitor(0)
        geo = mon.get_workarea()
        self.set_default_size(int(geo.width * 0.82), int(geo.height * 0.85))
        self.set_position(Gtk.WindowPosition.CENTER)
        outer.show_all()
        self.bar.show()
        self.card.show()

    def _backdrop_panel(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(14)
        T = [box]                               # where the helpers below put things

        def label(text, into=None):
            lb = Gtk.Label(label=text, xalign=0)
            lb.get_style_context().add_class("snip-label")
            (into or T[0]).pack_start(lb, False, False, 0)

        def grid():
            f = Gtk.Grid(column_spacing=2, row_spacing=2)
            T[0].pack_start(f, False, False, 0)
            return f

        def button(text, fn):
            b = Gtk.Button(label=text)
            b.get_style_context().add_class("bg-text")
            b.connect("clicked", lambda *_: fn())
            T[0].pack_start(b, False, False, 0)

        self.thumbs = {}

        def thumb(where, i, ident, paint, tip, fn=None):
            t = _Thumb(paint, tip, fn or (lambda: self._pick_bg(ident)))
            self.thumbs[ident] = t
            where.attach(t, i % 4, i // 4, 1, 1)

        bgA = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        bgB = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        def flip_bg():
            self.use_bg = not self.use_bg
            self._set("snip_use_bg", self.use_bg)
            bg_chip.set_active(self.use_bg)
            for part in (bgA, bgB):
                part.set_visible(self.use_bg)
            self._changed()
        bg_chip = snip.Toggle(tr("Background"), tr("Background"), flip_bg)
        bg_chip.set_active(self.use_bg)
        box.pack_start(bg_chip, False, False, 0)
        box.pack_start(bgA, False, False, 0)
        T[0] = bgA
        g = grid()
        for i, (ident, _b, _blobs) in enumerate(ABSTRACT):
            thumb(g, i, ident, lambda cr, w, h, k=ident: self._paint_bg(cr, w, h, k), ident.title())
        label(tr("Plain"))
        g = grid()
        names = {"black": tr("Black"), "gray": tr("Gray"), "white": tr("White")}
        for i, (ident, _col) in enumerate(PLAIN):
            thumb(g, i, ident, lambda cr, w, h, k=ident: self._paint_bg(cr, w, h, k), names[ident])
        thumb(g, 3, "color", self._paint_custom, tr("Custom color…"), self._choose_color)
        thumb(g, 4, "none", self._paint_none, tr("No background"))
        self.bg_rev = Gtk.Revealer()
        self.bg_picker = colorpick.ColorPanel(self._bg_colour, None, self._typing_done, self._dropper,
                                              timid=True)
        self.bg_picker.set_margin_top(4)
        self.bg_rev.add(self.bg_picker)
        T[0].pack_start(self.bg_rev, False, False, 0)
        button(tr("Choose background…"), self._browse)
        self._mark_bg()

        def slider(text, attr, lo, hi, key, fmt="%d", into=None):
            label(text, into)
            sl = snip.Slider(lo, hi, getattr(self, attr), lambda v: fmt % round(v),
                             lambda v: self._slide(attr, key, v))
            self.sliders[attr] = sl
            (into or T[0]).pack_start(sl, False, False, 0)

        def switch(text, attr, key, icon):
            """A toggle; returns the box for its settings, shown only while on."""
            more = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

            def flip():
                setattr(self, attr, not getattr(self, attr))
                self._set(key, getattr(self, attr))
                chip.set_active(getattr(self, attr))
                more.set_visible(getattr(self, attr))
                self._changed()
            chip = snip.Toggle(text, text, flip)
            chip.set_active(getattr(self, attr))
            T[0].pack_start(chip, False, False, 0)
            T[0].pack_start(more, False, False, 0)
            self.switches[attr] = chip
            return more

        def settings_of(more, attr):
            more.show_all()
            more.set_no_show_all(True)
            more.set_visible(getattr(self, attr))
        self.switches = {}

        label(tr("Picture shape"))
        self.ratio_btns = {}
        g = grid()
        g.set_column_homogeneous(True)
        for i, (name, _v) in enumerate(RATIOS):
            b = Gtk.Button(label=tr("Auto") if name == "auto" else name)
            b.get_style_context().add_class("bg-text")
            b.connect("clicked", lambda _b, n=name: self._pick_ratio(n))
            self.ratio_btns[name] = b
            g.attach(b, i % 4, i // 4, 1, 1)
        self._mark_ratio()
        slider(tr("Margin left and right"), "pad_x", 0, 400, "snip_pad_x")
        slider(tr("Margin above and below"), "pad_y", 0, 400, "snip_pad_y")
        T[0] = box
        self.size_label = Gtk.Label(xalign=0)
        self.size_label.get_style_context().add_class("snip-label")
        box.pack_start(self.size_label, False, False, 0)

        more = switch(tr("Rounded corners"), "img_round", "snip_img_round", "round")
        slider(tr("Picture corners"), "img_radius", 2, 60, "snip_img_radius", into=more)
        settings_of(more, "img_round")
        box.pack_start(bgB, False, False, 0)
        T[0] = bgB
        more = switch(tr("Shadow"), "shadow", "snip_shadow", "rect")
        slider(tr("Shadow size"), "shadow_size", 2, 60, "snip_shadow_size", into=more)
        slider(tr("Shadow opacity"), "shadow_alpha", 5, 90, "snip_shadow_alpha", "%d%%", into=more)
        settings_of(more, "shadow")
        slider(tr("Background corners"), "bg_radius", 0, 80, "snip_bg_radius")
        for text, attr in ((tr("Title"), "title_text"), (tr("Caption"), "caption_text")):
            label(text)
            tv = Gtk.TextView()
            tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            tv.set_left_margin(8)
            tv.set_right_margin(8)
            tv.set_top_margin(5)
            tv.set_bottom_margin(5)
            tv.get_buffer().connect("changed", lambda b, a=attr: self._set_text(
                a, b.get_text(b.get_start_iter(), b.get_end_iter(), False)))
            frame = Gtk.ScrolledWindow()
            frame.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            frame.set_size_request(-1, 58)
            frame.get_style_context().add_class("bg-field")
            frame.add(tv)
            T[0].pack_start(frame, False, False, 0)
        self.gap_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        T[0] = self.gap_box
        slider(tr("Line spacing"), "line_gap", -12, 30, "snip_line_gap", into=self.gap_box)
        bgB.pack_start(self.gap_box, False, False, 0)
        T[0] = box
        for part in (bgA, bgB):
            part.show_all()
            part.set_no_show_all(True)
            part.set_visible(self.use_bg)
        self.gap_box.set_no_show_all(True)
        self._show_gap()
        return box

    # ----------------------------------------------------------- backdrop
    def _changed(self):
        self.saved = False
        self.area.queue_draw()

    def _slide(self, attr, key, v):
        setattr(self, attr, round(v))
        self._set(key, round(v))
        if attr in ("pad_x", "pad_y"):             # the sliders add to the margins, whatever the edges were set to
            d = round(v) - self._last.get(attr, round(v))
            self._last[attr] = round(v)
            if attr == "pad_x":
                self.pad_l, self.pad_r = max(0, self.pad_l + d), max(0, self.pad_r + d)
            else:
                self.pad_t, self.pad_b = max(0, self.pad_t + d), max(0, self.pad_b + d)
        self._changed()

    def _pick_ratio(self, name):
        self.ratio = name
        self._set("snip_ratio", name)
        self._mark_ratio()
        self._changed()

    def _mark_ratio(self):
        for name, b in self.ratio_btns.items():
            ctx = b.get_style_context()
            (ctx.add_class if name == self.ratio else ctx.remove_class)("on")

    def _set_text(self, attr, text):
        setattr(self, attr, text.strip())
        self.saved = False
        self._show_gap()
        self.area.queue_draw()

    def _show_gap(self):
        self.gap_box.set_visible(bool(self.title_text or self.caption_text))

    def _pick_bg(self, ident, image=None, keep=True):
        """keep=False: a picture opened just this once, not remembered."""
        self.bg = ident
        if ident != "color":
            self.bg_rev.set_reveal_child(False)
        if image:
            self.bg_image = image
        if keep:
            if image:
                self._set("snip_bg_image", image)
            self._set("snip_bg", ident)
        self._mark_bg()
        if self.gallery is not None:
            self.gallery.mark()
        self._changed()

    def _choose_color(self):
        """The colour with the cog: use it, and open what changes it."""
        on = self.bg != "color" or not self.bg_rev.get_reveal_child()
        if self.bg != "color":
            self._pick_bg("color")
        self.bg_picker.set_hex(self.bg_color)
        self.bg_rev.set_reveal_child(on)

    def _bg_colour(self, code):
        self.bg_color = code
        self._set("snip_bg_color", code)
        if self.bg != "color":
            self._pick_bg("color")
        self.thumbs["color"].queue_draw()
        self._changed()

    def _fit_card(self):
        self.layer_list.set_visible(True)       # the card scrolls here

    def _dropper_shot(self):
        return snip.grab_screen()               # an ordinary window: anything on the screen, as it is now

    def _mark_bg(self):
        for ident, t in self.thumbs.items():
            t.active = ident == self.bg
            t.queue_draw()

    def _image(self, path):
        if path not in self._bg_cache:
            try:
                pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 2400, 2400, True)
                self._bg_cache[path] = Gdk.cairo_surface_create_from_pixbuf(pix, 1, None), \
                    pix.get_width(), pix.get_height()
            except GLib.Error:
                self._bg_cache[path] = None
        return self._bg_cache[path]

    def _cover(self, cr, path, w, h):
        img = self._image(path)
        if not img:
            cr.set_source_rgb(0.2, 0.2, 0.22)
            cr.paint()
            return
        surf, iw, ih = img
        k = max(w / iw, h / ih)
        cr.save()
        cr.translate((w - iw * k) / 2, (h - ih * k) / 2)
        cr.scale(k, k)
        cr.set_source_surface(surf, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint()
        cr.restore()

    def _first_folders(self):
        pics = os.path.dirname(default_folder())
        found = [f for f in (default_folder(), pics, "/usr/share/backgrounds/linuxmint",
                             "/usr/share/backgrounds") if os.path.isdir(f)]
        return found or [pics]

    def _open_image(self):
        dlg = Gtk.FileChooserDialog(title=tr("Open image…"), transient_for=self.gallery or self,
                                    action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons(tr("Cancel"), Gtk.ResponseType.CANCEL, tr("Open image…"), Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.add_pixbuf_formats()
        dlg.set_filter(flt)
        path = dlg.get_filename() if dlg.run() == Gtk.ResponseType.OK else None
        dlg.destroy()
        if path:
            self._pick_bg("image", path, keep=False)

    def _browse(self):
        if self.gallery is None:
            self.gallery = Gallery(self)
            self.gallery.connect("destroy", lambda *_: setattr(self, "gallery", None))
        self.gallery.present()

    def save_folders(self):
        self._set("snip_bg_folders", list(self.folders))

    def _paint_custom(self, cr, w, h):
        """The custom colour with a cog, so it reads as "choose your own"."""
        self._paint_bg(cr, w, h, "color")
        cx, cy, r = w / 2, h / 2, min(w, h) * 0.3
        cr.new_path()
        r = min(w, h) * 0.34
        light = sum(k * v for k, v in zip((0.299, 0.587, 0.114), snip._rgb(self.bg_color))) > 0.6
        cr.set_source_rgb(*((0.1, 0.1, 0.12) if light else (1, 1, 1)))
        for i in range(16):
            a = math.pi * i / 8
            rad = r if i % 2 == 0 else r * 0.72
            for da in (-0.13, 0.13):
                cr.line_to(cx + math.cos(a + da) * rad, cy + math.sin(a + da) * rad)
        cr.close_path()
        cr.new_sub_path()
        cr.arc_negative(cx, cy, r * 0.32, 2 * math.pi, 0)
        cr.fill()

    def _paint_none(self, cr, w, h):
        for y in range(0, int(h) + 8, 8):
            for x in range(0, int(w) + 8, 8):
                v = 0.75 if (x + y) // 8 % 2 else 0.55
                cr.rectangle(x, y, 8, 8)
                cr.set_source_rgb(v, v, v)
                cr.fill()

    def _paint_bg(self, cr, w, h, ident):
        """Fill a w x h area (already clipped) with the backdrop."""
        cr.rectangle(0, 0, w, h)
        if ident == "none":
            cr.new_path()
            return
        if ident == "image":
            cr.new_path()
            self._cover(cr, self.bg_image, w, h)
            return
        plain = dict(PLAIN)
        if ident in plain or ident == "color":
            cr.set_source_rgb(*snip._rgb(plain.get(ident, self.bg_color)))
            cr.fill()
            return
        _i, base, blobs = next((a for a in ABSTRACT if a[0] == ident), ABSTRACT[0])
        cr.set_source_rgb(*snip._rgb(base))
        cr.fill()
        big = max(w, h)
        for bx, by, br, col in blobs:
            g = cairo.RadialGradient(bx * w, by * h, 0, bx * w, by * h, br * big)
            r, gr, b = snip._rgb(col)
            g.add_color_stop_rgba(0, r, gr, b, 1)
            g.add_color_stop_rgba(0.55, r, gr, b, 0.55)
            g.add_color_stop_rgba(1, r, gr, b, 0)
            cr.set_source(g)
            cr.rectangle(0, 0, w, h)
            cr.fill()

    # ---------------------------------------------------------- composing
    def _text(self, cr, text, size, bold, width):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Sans %s%d" % ("Bold " if bold else "", size)))
        lay.set_width(int(max(40, width) * Pango.SCALE))
        lay.set_alignment(Pango.Alignment.CENTER)
        lay.set_wrap(Pango.WrapMode.WORD_CHAR)
        lay.set_spacing(int(self.line_gap * Pango.SCALE))
        lay.set_text(text, -1)
        return lay

    def _layout(self):
        """-> (width, height, picture x, picture y, title, caption), logical px.
        The title and the caption live in the margins: they never change the size."""
        if not self.use_bg:
            return self.W, self.H, 0, 0, None, None
        px, head, foot = self.pad_l, self.pad_t, self.pad_b
        w = self.W + self.pad_l + self.pad_r
        tsize = max(14, min(44, int(self.W / 38)))
        csize = max(10, int(tsize * 0.6))
        title = (self.title_text, tsize) if self.title_text else None
        caption = (self.caption_text, csize) if self.caption_text else None
        h = head + self.H + foot
        ratio = dict(RATIOS).get(self.ratio)
        if ratio:                                   # grow the short side, picture stays centred
            if w / h < ratio:
                px += (h * ratio - w) / 2
                w = h * ratio
            else:
                extra = w / ratio - h
                head += extra / 2
                h += extra
        return w, h, px, head, title, caption

    def _ink(self):
        if self.bg in ("white", "none", "peach"):
            return (0.08, 0.08, 0.1)
        if self.bg == "color":
            r, g, b = snip._rgb(self.bg_color)
            if 0.299 * r + 0.587 * g + 0.114 * b > 0.6:
                return (0.08, 0.08, 0.1)
        return (1, 1, 1)

    def _paint_shadow(self, cr, px, py, radius):
        """A soft shadow: many faint layers, so there are no visible steps."""
        size = self.shadow_size
        n = max(8, int(size))
        step = 1 - (1 - self.shadow_alpha / 100.0) ** (1.0 / n)
        drop = size * 0.3
        for i in range(n):
            grow = size * (0.5 - i / (n - 1.0))        # from outside the picture to inside it
            squircle(cr, px - grow, py + drop - grow, self.W + 2 * grow, self.H + 2 * grow,
                     max(1, radius + grow))
            cr.set_source_rgba(0, 0, 0, step)
            cr.fill()

    def _compose(self, cr, live=False):
        """The finished picture at logical size. live: also the shape being drawn."""
        w, h, px, py, title, caption = self._layout()
        cr.save()
        if self.use_bg and self.bg_radius:
            squircle(cr, 0, 0, w, h, self.bg_radius)
        else:
            cr.rectangle(0, 0, w, h)
        cr.clip()
        radius = self.img_radius if self.img_round else 0
        if self.use_bg:
            self._paint_bg(cr, w, h, self.bg)
            if self.shadow:
                self._paint_shadow(cr, px, py, radius)
            for text, ty, bold in ((title, None, True), (caption, "foot", False)):
                if not text:
                    continue
                lay = self._text(cr, text[0], text[1], bold, w - 32)
                th = lay.get_pixel_size()[1]
                y = max(4, (py - th) / 2) if ty is None else \
                    min(h - th - 4, py + self.H + (h - py - self.H - th) / 2)
                cr.move_to(16, y)
                cr.set_source_rgb(*self._ink())
                PangoCairo.show_layout(cr, lay)
        cr.translate(px, py)
        cr.save()                                   # the screenshot itself
        if radius:
            squircle(cr, 0, 0, self.W, self.H, radius)
        else:
            cr.rectangle(0, 0, self.W, self.H)
        cr.clip()
        cr.save()
        cr.scale(1.0 / self.sc, 1.0 / self.sc)
        cr.set_source_surface(self.surface, 0, 0)
        cr.paint()
        cr.restore()
        cr.restore()
        base = self._base()                         # shapes and text may reach over the backdrop
        for it in (self._live() if live else self.items):
            self._paint_item(cr, it, base)
        cr.restore()

    def _draw(self, _w, cr):
        self.layer_list.refresh()
        aw, ah = self.area.get_allocated_width(), self.area.get_allocated_height()
        w, h, px, py, _t, _c = self._layout()
        fit = self._fit_lock or min((aw - 24) / w, (ah - 24) / h, 1.5)
        self._fit = fit
        z = fit * self.zoom_mul
        ox, oy = (aw - w * z) / 2 + self.pan[0], (ah - h * z) / 2 + self.pan[1]
        moved = self.view != (z, ox, oy)
        self.view = (z, ox, oy)
        if moved and self.entry:
            self._place_entry()
        self.size_label.set_text("%d × %d px  ·  %d%%" % (round(w * self.sc), round(h * self.sc),
                                                          round(z * 100)))
        if self.dark_picture:                   # a black screenshot would vanish into the window
            cr.set_source_rgb(0.27, 0.27, 0.30)
            cr.paint()
        cr.save()
        cr.translate(ox, oy)
        cr.scale(z, z)
        if self.use_bg and self.bg == "none":
            cr.save()
            if self.bg_radius:
                squircle(cr, 0, 0, w, h, self.bg_radius)
            else:
                cr.rectangle(0, 0, w, h)
            cr.clip()
            self._paint_none(cr, w, h)
            cr.restore()
        self._compose(cr, live=True)
        cr.translate(px, py)
        if self.sel_item is not None and self.sel_item in self.items:
            self._outline(cr, self.sel_item)
        self._draw_shape_controls(cr)
        cr.restore()
        if self.use_bg:
            self._draw_edges(cr)
        self._paint_toast(cr)
        return True

    # the backdrop's edges: a small handle in the middle of each, drag to move it
    def _edge_handles(self):
        w, h, _px, _py, _t, _c = self._layout()
        z, ox, oy = self.view
        return {"left": (ox, oy + h * z / 2, False), "right": (ox + w * z, oy + h * z / 2, False),
                "top": (ox + w * z / 2, oy, True), "bottom": (ox + w * z / 2, oy + h * z, True)}

    def _draw_edges(self, cr):
        for side, (x, y, horiz) in self._edge_handles().items():
            lw, lh = (34, 7) if horiz else (7, 34)
            inset = 7                               # inside the backdrop, clear of the window edge
            cx = x + (inset if side == "left" else -inset if side == "right" else 0)
            cy = y + (inset if side == "top" else -inset if side == "bottom" else 0)
            squircle(cr, cx - lw / 2, cy - lh / 2, lw, lh, 3.5)
            on = self.edge and self.edge[0] == side
            cr.set_source_rgba(1, 1, 1, 0.95 if on else 0.6)
            cr.fill_preserve()
            cr.set_source_rgba(0, 0, 0, 0.35)
            cr.set_line_width(1)
            cr.stroke()

    def _edge_at(self, x, y):
        if not self.use_bg:
            return None
        for side, (hx, hy, horiz) in self._edge_handles().items():
            dx, dy = (hx - 24, hy - 12) if horiz else (hx - 12, hy - 24)
            ww, hh = (48, 26) if horiz else (26, 48)
            if side in ("left", "right"):
                dx = hx - 16 if side == "left" else hx - 24
            if dx <= x <= dx + ww and dy <= y <= dy + hh:
                return side
        return None

    def _scroll(self, _w, ev):
        """The wheel zooms the picture around the pointer."""
        d = {Gdk.ScrollDirection.UP: 1, Gdk.ScrollDirection.DOWN: -1}.get(ev.direction, 0)
        if not d:
            return True
        z, ox, oy = self.view
        w, h, _px, _py, _t, _c = self._layout()
        u, v = (ev.x - ox) / z, (ev.y - oy) / z
        self.zoom_mul = min(8.0, max(0.2, self.zoom_mul * (1.1 if d > 0 else 1 / 1.1)))
        z2 = self._fit * self.zoom_mul
        aw, ah = self.area.get_allocated_width(), self.area.get_allocated_height()
        self.pan = [ev.x - u * z2 - (aw - w * z2) / 2, ev.y - v * z2 - (ah - h * z2) / 2]
        if abs(self.zoom_mul - 1) < 0.04:
            self.zoom_mul, self.pan = 1.0, [0.0, 0.0]
        self.area.queue_draw()
        return True

    def _reset_view(self):
        self.zoom_mul, self.pan = 1.0, [0.0, 0.0]
        self.area.queue_draw()

    # ------------------------------------------------------------- input
    def _canvas(self):
        """The whole picture with its backdrop, in picture coordinates."""
        w, h, px, py, _t, _c = self._layout()
        return -px, -py, w - px, h - py

    def _room(self):
        if self.tool == "pixelate":             # blurring only makes sense on the screenshot
            return 0, 0, self.W, self.H
        return self._canvas()

    def _clamp(self, x, y):
        l, t, r, b = self._room()
        return min(max(x, l), r), min(max(y, t), b)

    def _to_picture(self, ev):
        z, ox, oy = self.view
        _w, _h, px, py, _t, _c = self._layout()
        return _Event(ev, (ev.x - ox) / z - px, (ev.y - oy) / z - py)

    def _press(self, w, ev):
        if ev.button == 2:                          # the middle button moves the picture
            self.edge = ("pan", ev.x, ev.y, list(self.pan))
            return True
        if ev.button != 1:
            return True
        side = self._edge_at(ev.x, ev.y)
        if side and ev.type == Gdk.EventType._2BUTTON_PRESS:      # double click: back to the middle margin
            attr, key = ("pad_x", "snip_pad_x") if side in ("left", "right") else ("pad_y", "snip_pad_y")
            setattr(self, attr, 64)                    # both edges of the pair, back to the default
            self._set(key, 64)
            self.sliders[attr].set_value(64)
            self._last[attr] = 64
            if attr == "pad_x":
                self.pad_l = self.pad_r = 64
            else:
                self.pad_t = self.pad_b = 64
            self.saved = False
            self.area.queue_draw()
            return True
        if side:
            self._commit_text()
            if self.ratio != "auto":
                self._pick_ratio("auto")
            self.edge = (side, ev.x, ev.y, (self.pad_l, self.pad_r, self.pad_t, self.pad_b))
            self._fit_lock = self._fit
            return True
        had = len(self.hist)
        res = snip.Snip._press(self, w, self._to_picture(ev))
        self.bar.show()
        if len(self.hist) != had:
            self.saved = False
        return res

    def _motion(self, w, ev):
        if self.edge:
            side, x0, y0, start = self.edge
            if side == "pan":
                self.pan = [start[0] + ev.x - x0, start[1] + ev.y - y0]
            else:
                z = self.view[0]
                k = 2.0 / z
                l, r, t, b = start
                if ev.state & Gdk.ModifierType.MOD1_MASK:       # Alt: both edges of the pair, around the picture
                    k = 1.0 / z
                    if side in ("left", "right"):
                        d = ((ev.x - x0) if side == "right" else (x0 - ev.x)) * k
                        l, r = l + d, r + d
                    else:
                        d = ((ev.y - y0) if side == "bottom" else (y0 - ev.y)) * k
                        t, b = t + d, b + d
                elif side == "left":
                    l = l - (ev.x - x0) * k
                elif side == "right":
                    r = r + (ev.x - x0) * k
                elif side == "top":
                    t = t - (ev.y - y0) * k
                else:
                    b = b + (ev.y - y0) * k
                self.pad_l, self.pad_r, self.pad_t, self.pad_b = [max(0, round(v)) for v in (l, r, t, b)]
                self.saved = False
            self.area.queue_draw()
            return True
        side = self._edge_at(ev.x, ev.y)
        if side:
            self._set_cursor("ew-resize" if side in ("left", "right") else "ns-resize")
            return True
        return snip.Snip._motion(self, w, self._to_picture(ev))

    def _release(self, w, ev):
        if self.edge:
            side = self.edge[0]
            self.edge, self._fit_lock = None, None
            if side != "pan":                       # remember the margins, and show them on the sliders
                self.pad_x = round((self.pad_l + self.pad_r) / 2)
                self.pad_y = round((self.pad_t + self.pad_b) / 2)
                for attr, key in (("pad_x", "snip_pad_x"), ("pad_y", "snip_pad_y")):
                    self._set(key, getattr(self, attr))
                    sl = self.sliders[attr]
                    sl.set_value(getattr(self, attr))
                    self._last[attr] = round(sl.value)
            self.area.queue_draw()
            return True
        had = len(self.hist)
        res = snip.Snip._release(self, w, self._to_picture(ev))
        if len(self.hist) != had:
            self.saved = False
        return res

    def _to_screen(self, x, y):
        z, ox, oy = self.view
        _w, _h, px, py, _t, _c = self._layout()
        return ox + (x + px) * z, oy + (y + py) * z, z

    def _key(self, w, ev):
        ctrl = ev.state & Gdk.ModifierType.CONTROL_MASK
        focus = self.get_focus()
        if isinstance(focus, (Gtk.Entry, Gtk.TextView)) and not (self.entry and focus is self.entry[0]):
            return False                        # typing a title or caption
        if ev.keyval == Gdk.KEY_Escape:
            if self.entry:
                self._cancel_text()
            else:
                self.sel_item = None
                self.area.queue_draw()
            return True
        if not self.entry:
            if ev.keyval == Gdk.KEY_0 and not ctrl:
                self._reset_view()
                return True
            if ctrl and ev.keyval in (Gdk.KEY_a, Gdk.KEY_A, Gdk.KEY_q, Gdk.KEY_Q):
                if ev.keyval in (Gdk.KEY_q, Gdk.KEY_Q):
                    self.close()
                return True
            if ev.keyval in (Gdk.KEY_space, Gdk.KEY_F1):
                return True
        return snip.Snip._key(self, w, ev)

    # capture-screen behaviour that a normal window does not have
    def _grab(self):
        return False

    def _first_press(self, *_):
        pass

    def take_back(self):
        pass

    def _place_toolbar(self):
        return False

    def _hover_cursor(self):
        self._set_cursor("default" if self.tool == "pick" else "crosshair")

    # ------------------------------------------------------------ output
    def _result(self):
        w, h = self._layout()[:2]
        pw, ph = max(1, round(w * self.sc)), max(1, round(h * self.sc))
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, pw, ph)
        cr = cairo.Context(surf)
        cr.scale(self.sc, self.sc)
        self._compose(cr)
        return Gdk.pixbuf_get_from_surface(surf, 0, 0, pw, ph)

    def _copy(self):
        self._commit_text()
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_image(self._result())
        clip.store()
        self.saved = True
        self._flash(tr("Image copied to the clipboard"))
        be.spawn(["notify-send", "-a", "GlassDeck", "-i", "camera-photo",
                  tr("Screenshot copied"), tr("Copied to the clipboard")])

    def _save(self):
        self._commit_text()
        path = be.Screenshot.new_path()
        try:
            self._result().savev(path, "png", [], [])
        except GLib.Error:
            return
        self.saved = True
        be.spawn(["notify-send", "-a", "GlassDeck", "-i", path, tr("Screenshot saved"),
                  os.path.basename(path)])

    def _save_as(self):
        self._commit_text()
        if snip.save_as(self, self._result()):
            self.saved = True

    def _pin(self):
        self._commit_text()
        source = (self.pix, [dict(i) for i in self.items], self.app)
        corner = self.img_radius if self.img_round else 0
        snip.Pinned(self._result(), self.sc, (80, 80), self.bg_radius * self.sc, source, corner)

    def _ask_close(self, *_):
        if self.saved:
            return False
        dlg = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                text=tr("Close without saving?"))
        dlg.add_buttons(tr("Cancel"), Gtk.ResponseType.CANCEL, tr("Close"), Gtk.ResponseType.OK)
        answer = dlg.run()
        dlg.destroy()
        return answer != Gtk.ResponseType.OK

    def finish(self):
        """The toolbar's close button."""
        if not self._ask_close():
            self.destroy()


class Gallery(Gtk.Window):
    """Your own backdrops: picture folders on the left, their pictures on the right."""

    def __init__(self, editor):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.editor, self.todo, self.job = editor, [], 0
        self.set_transient_for(editor)
        self.set_title(tr("Background"))
        self.set_default_size(900, 600)
        self.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        round_window(self, editor._macmint_radius())

        self.folders = Gtk.ListBox()
        self.folders.connect("row-selected", self._show_folder)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.folders)
        left.pack_start(scroll, True, True, 0)
        tools = Gtk.Box(spacing=6)

        def button(text, tip, fn):
            b = Gtk.Button(label=text)
            b.set_tooltip_text(tip)
            b.get_style_context().add_class("bg-text")
            b.connect("clicked", lambda *_: fn())
            tools.pack_start(b, False, False, 0)
            return b
        button("+", tr("Add a folder"), self._add_folder)
        self.minus = button("−", tr("Remove the folder from this list (files stay)"), self._remove_folder)
        left.pack_start(tools, False, False, 0)
        open_btn = Gtk.Button(label=tr("Open image…"))
        open_btn.get_style_context().add_class("bg-text")
        open_btn.connect("clicked", lambda *_: editor._open_image())
        left.pack_start(open_btn, False, False, 0)
        left.set_size_request(200, -1)

        self.pictures = Gtk.FlowBox()
        self.pictures.set_valign(Gtk.Align.START)
        self.pictures.set_homogeneous(True)
        self.pictures.set_max_children_per_line(8)
        self.pictures.set_activate_on_single_click(True)
        self.pictures.connect("child-activated", lambda _f, c: c.choose())
        right = Gtk.ScrolledWindow()
        right.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        right.add(self.pictures)

        box = Gtk.Box(spacing=12)
        box.set_border_width(12)
        box.get_style_context().add_class("gallery")
        box.pack_start(left, False, False, 0)
        box.pack_start(right, True, True, 0)
        self.add(box)
        self.connect("destroy", lambda *_: self._stop())
        folder = os.path.dirname(editor.bg_image)
        self._fill_folders(editor.folders.index(folder) if folder in editor.folders else 0)
        self.show_all()

    def _fill_folders(self, select):
        for row in self.folders.get_children():
            self.folders.remove(row)
        for path in self.editor.folders:
            row = Gtk.ListBoxRow()
            row.path = path
            lb = Gtk.Label(label="📁  " + (os.path.basename(path.rstrip("/")) or path), xalign=0)
            lb.set_ellipsize(Pango.EllipsizeMode.END)
            row.set_tooltip_text(path)
            row.add(lb)
            self.folders.add(row)
        self.folders.show_all()
        rows = self.folders.get_children()
        if rows:
            self.folders.select_row(rows[min(select, len(rows) - 1)])
        else:
            self._show_folder(None, None)

    def _add_tile(self, widget, name, ident, choose):
        child = Gtk.FlowBoxChild()
        child.ident, child.choose = ident, choose
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        widget.set_halign(Gtk.Align.CENTER)
        v.pack_start(widget, False, False, 0)
        lb = Gtk.Label(label=name)
        lb.set_ellipsize(Pango.EllipsizeMode.END)
        lb.set_max_width_chars(18)
        v.pack_start(lb, False, False, 0)
        child.add(v)
        self.pictures.add(child)
        child.show_all()

    def mark(self):
        """Highlight the backdrop in use, when it is on this page."""
        ed = self.editor
        now = ed.bg_image if ed.bg == "image" else ed.bg
        self.pictures.unselect_all()
        for child in self.pictures.get_children():
            if child.ident == now:
                self.pictures.select_child(child)
            child.queue_draw()

    def _stop(self):
        if self.job:
            GLib.source_remove(self.job)
            self.job = 0

    def _show_folder(self, _list, row):
        self._stop()
        for child in self.pictures.get_children():
            self.pictures.remove(child)
        self.minus.set_sensitive(row is not None)
        if row is None:
            return
        try:
            names = sorted((n for n in os.listdir(row.path) if n.lower().endswith(IMAGE_TYPES)),
                           key=str.lower)
        except OSError:
            names = []
        self.todo = [os.path.join(row.path, n) for n in names[:300]]
        if self.todo:                       # one thumbnail at a time keeps the window alive
            self.job = GLib.idle_add(self._next_thumb)

    def _next_thumb(self):
        path = self.todo.pop(0)
        try:
            pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 320, 200, True)
        except GLib.Error:
            pix = None
        if pix is not None:
            k = max(150 / pix.get_width(), 92 / pix.get_height())
            pw, ph = max(150, round(pix.get_width() * k)), max(92, round(pix.get_height() * k))
            pix = pix.scale_simple(pw, ph, GdkPixbuf.InterpType.BILINEAR)
            pix = pix.new_subpixbuf((pw - 150) // 2, (ph - 92) // 2, 150, 92)
            self._add_tile(Gtk.Image.new_from_pixbuf(pix), os.path.splitext(os.path.basename(path))[0],
                           path, lambda p=path: self.editor._pick_bg("image", p))
            if self.editor.bg == "image" and self.editor.bg_image == path:
                self.pictures.select_child(self.pictures.get_children()[-1])
        if self.todo:
            return True
        self.job = 0
        return False

    def _add_folder(self):
        dlg = Gtk.FileChooserDialog(title=tr("Add a folder"), transient_for=self,
                                    action=Gtk.FileChooserAction.SELECT_FOLDER)
        dlg.add_buttons(tr("Cancel"), Gtk.ResponseType.CANCEL, tr("Add a folder"), Gtk.ResponseType.OK)
        path = dlg.get_filename() if dlg.run() == Gtk.ResponseType.OK else None
        dlg.destroy()
        if path:
            self.add_folder(path)

    def add_folder(self, path):
        if path not in self.editor.folders:
            self.editor.folders.append(path)
            self.editor.save_folders()
        self._fill_folders(self.editor.folders.index(path))

    def _remove_folder(self):
        row = self.folders.get_selected_row()
        if row is not None:
            i = self.editor.folders.index(row.path)
            self.editor.folders.remove(row.path)
            self.editor.save_folders()
            self._fill_folders(max(0, i - 1))


def open_editor(app, pixbuf, scale, items, corner=0):
    win = Editor(app, pixbuf, scale, items, corner)
    win.show()
    win.present()
    return win
