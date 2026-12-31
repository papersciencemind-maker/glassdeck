"""How the text on a screenshot looks: font, size, bold / italic / underline and alignment, and the list to choose a font from."""
import subprocess

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo

from . import colorpick
from .i18n import tr

SMALL, LARGE = 8, 200               # points
DEFAULT = {"font": "Sans", "pt": 14, "bold": True, "italic": False, "under": False, "align": "left"}
ALIGN = {"left": (Pango.Alignment.LEFT, Gtk.Justification.LEFT, 0.0),
         "center": (Pango.Alignment.CENTER, Gtk.Justification.CENTER, 0.5),
         "right": (Pango.Alignment.RIGHT, Gtk.Justification.RIGHT, 1.0)}
_fonts = None


def clean(found):
    """The six settings from what the config file holds."""
    out = dict(DEFAULT)
    if isinstance(found, dict):
        for key in ("bold", "italic", "under"):
            out[key] = bool(found.get(key, out[key]))
        if found.get("align") in ALIGN:
            out["align"] = found["align"]
        if isinstance(found.get("font"), str) and found["font"].strip():
            out["font"] = found["font"]
        try:
            out["pt"] = limit(found.get("pt", out["pt"]))
        except (TypeError, ValueError, OverflowError):
            pass
    return out


def limit(pt):
    return int(min(LARGE, max(SMALL, round(float(pt)))))


def points(it):
    """The size of a text; one from before it had its own took it from the thickness of the lines."""
    return it.get("pt") or int(8 + it["size"] * 1.1)


def description(it, zoom=1.0):
    fd = Pango.FontDescription()
    fd.set_family(it.get("font", "Sans"))
    fd.set_weight(Pango.Weight.BOLD if it.get("bold", True) else Pango.Weight.NORMAL)
    fd.set_style(Pango.Style.ITALIC if it.get("italic") else Pango.Style.NORMAL)
    fd.set_size(max(1, int(points(it) * zoom * Pango.SCALE)))
    return fd


def markup(it, text):
    """The text with its underline, and without the hyphens Pango puts in where a long word is broken."""
    text = GLib.markup_escape_text(text)
    if it.get("under"):
        text = "<u>%s</u>" % text
    return '<span insert_hyphens="false">%s</span>' % text if Pango.version() >= 14400 else text


def outline_width(it):
    """The edge around the letters: thinner on small ones, and growing with large ones."""
    pt = points(it)
    return min(3.0, pt * 0.22) if pt < 34 else pt * 0.088


def step(pt, d):
    """One step larger or smaller: single points for small text, more for large."""
    by = 1 if pt + min(d, 0) < 40 else (2 if pt + min(d, 0) < 80 else 5)
    return limit(pt + d * by)


def fonts():
    """[(family, readable)]: those that can write Latin letters first, then those for other scripts and symbols."""
    global _fonts
    if _fonts is None:
        names = sorted({f.get_name() for f in PangoCairo.FontMap.get_default().list_families()}, key=str.lower)
        try:
            out = subprocess.run(["fc-list", ":lang=en", "family"], capture_output=True, text=True, timeout=3).stdout
            latin = {part.strip() for line in out.splitlines() for part in line.split(",")}
        except (OSError, subprocess.SubprocessError):
            latin = set(names)
        latin |= {"Sans", "Serif", "Monospace"}
        latin -= {"D050000L", "Standard Symbols PS"}
        general = [n for n in ("Sans", "Serif", "Monospace") if n in names]
        rest = [n for n in names if n not in general and n.lower() != "system-ui"]
        _fonts = ([(n, True) for n in general] + [(n, True) for n in rest if n in latin]
                  + [(n, False) for n in rest if n not in latin])
    return _fonts


class FontList(Gtk.Box):
    """The installed fonts, each name written in its own font, with a box to search. on_pick(family, typing): typing
    says the keyboard is still in the search box; on_done(): it is free again."""

    def __init__(self, on_pick, on_done):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.on_pick, self.on_done = on_pick, on_done
        self.search = Gtk.Entry()
        self.search.get_style_context().add_class("cp-entry")
        self.search.get_style_context().add_class("font-search")
        self.search.set_placeholder_text(tr("Search fonts"))
        colorpick.shy(self.search)
        self.search.connect("changed", lambda *_: self._filter())
        self.search.connect("activate", self._first)
        self.search.connect("key-press-event", self._key)
        self.pack_start(self.search, False, False, 0)
        self.store = Gtk.ListStore(str, str)            # the name, and the font to write it in
        self.view = Gtk.TreeView(model=self.store, headers_visible=False, enable_search=False)
        self.view.set_can_focus(False)
        self.view.set_activate_on_single_click(True)
        self.view.set_hover_selection(False)
        self.view.set_tooltip_column(0)
        self.view.get_style_context().add_class("font-list")
        cell = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END, size_points=11)
        cell.set_fixed_size(200, 28)
        col = Gtk.TreeViewColumn("", cell, text=0, family=1)
        col.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        self.view.append_column(col)
        self.view.set_fixed_height_mode(True)
        self.view.connect("row-activated", lambda _v, path, _c: self._pick(self.store[path][0], False))
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_size_request(224, 172)
        self.scroll.set_overlay_scrolling(False)
        self.scroll.get_style_context().add_class("font-frame")
        self.scroll.add(self.view)
        self.pack_start(self.scroll, False, False, 0)
        self.now = "Sans"

    def open(self, family):
        self.now = family
        self.search.set_text("")
        self._filter()

    def _filter(self):
        words = self.search.get_text().lower().split()
        self.view.set_model(None)
        self.store.clear()
        at = None
        for name, readable in fonts():
            if all(w in name.lower() for w in words):
                if name == self.now:
                    at = len(self.store)
                self.store.append((name, name if readable else "Sans"))
        self.view.set_model(self.store)
        if at is None:
            return
        path = Gtk.TreePath.new_from_indices([at])
        self.view.get_selection().select_path(path)

        def show():
            if self.view.get_model() is not None and at < len(self.store):
                self.view.scroll_to_cell(path, None, True, 0.4, 0)
            return False
        GLib.idle_add(show)

    def _pick(self, family, typing=True):
        self.now = family
        self.on_pick(family, typing)

    def _next(self, d):
        """The arrow keys try one font after the other."""
        names = [row[0] for row in self.store]
        if names:
            i = names.index(self.now) + d if self.now in names else 0
            i = min(max(i, 0), len(names) - 1)
            path = Gtk.TreePath.new_from_indices([i])
            self.view.get_selection().select_path(path)
            self.view.scroll_to_cell(path, None, False, 0, 0)
            self._pick(names[i])

    def _first(self, *_):
        if self.search.get_text().strip() and len(self.store):
            names = [row[0] for row in self.store]
            self._pick(self.now if self.now in names else names[0])
        self.on_done()

    def _key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.on_done()
            return True
        d = {Gdk.KEY_Up: -1, Gdk.KEY_Down: 1}.get(ev.keyval)
        if d:
            self._next(d)
            return True
        return False
