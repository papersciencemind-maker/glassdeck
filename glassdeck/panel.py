"""The GlassDeck panel window (macOS-style Control Center)."""
import math
import json
import os
import subprocess
import threading
import urllib.parse
import urllib.request

import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, PangoCairo

from .i18n import LANGUAGES, tr
from . import frame, liquid, __version__
from . import backends as be
from . import shortcuts
from . import style
from . import wallpaper
from . import widgets as w
from .config import ITEMS, LABELS, MODE_NAMES, MODES, SECTIONS
from .live import LiveUpdates

DEFAULT_ACCENT = "#0a84ff"
PANEL_WIDTH = 336      # content width (px) – macOS Control Center is ~320pt
MARGIN = 40            # transparent margin around the panel: the drop shadow, the screen frame's corners
SHADOW = 22            # how far the drop shadow reaches
RADIUS = 18            # panel corner radius
LIQUID_RADIUS = 26     # on Liquid Glass: the tiles' own 16 and the 10 between them and the edge, so both curves run together
MAIN_FROST = 0.5
PINNED = ("settings", "edit", "shortcuts")      # pages one reads and tries things on: only a press outside closes them
EDGE_GAP = 8           # distance from screen edge / top panel


def rounded_rect(cr, x, y, wd, ht, r):
    w.squircle(cr, x, y, wd, ht, r)


class Throttle:
    """Coalesce rapid slider updates: at most one backend call in flight."""

    def __init__(self, func):
        self.func = func
        self.pending = None
        self.busy = False
        self.lock = threading.Lock()

    def __call__(self, value):
        with self.lock:
            self.pending = value
            if self.busy:
                return
            self.busy = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            with self.lock:
                value, self.pending = self.pending, None
                if value is None:
                    self.busy = False
                    return
            try:
                self.func(value)
            except Exception:
                pass


class AlbumArt(Gtk.DrawingArea):
    SIZE = 42

    def __init__(self, size=None):
        super().__init__()
        self.SIZE = size or AlbumArt.SIZE
        self.set_size_request(self.SIZE, self.SIZE)
        self.pixbuf = None
        self.connect("draw", self._draw)

    def set_pixbuf(self, pb):
        self.pixbuf = pb
        self.queue_draw()

    def _draw(self, _w, cr):
        s = self.SIZE
        rounded_rect(cr, 0, 0, s, s, 8)
        cr.clip()
        if self.pixbuf is None:
            cr.set_source_rgba(0.5, 0.5, 0.55, 0.35)
            cr.paint()
            cr.set_source_rgba(1, 1, 1, 0.9)
            note = PangoCairo.create_layout(cr)          # Pango finds a font that has the note
            note.set_font_description(Pango.FontDescription("Sans %d" % max(9, s * 0.36)))
            note.set_text("♪", -1)
            nw, nh = note.get_pixel_size()
            cr.move_to((s - nw) / 2, (s - nh) / 2)
            PangoCairo.show_layout(cr, note)
            return
        pb = self.pixbuf
        sc = max(s / pb.get_width(), s / pb.get_height())
        cr.scale(sc, sc)
        Gdk.cairo_set_source_pixbuf(cr, pb, (s / sc - pb.get_width()) / 2,
                                    (s / sc - pb.get_height()) / 2)
        cr.paint()


class Panel(Gtk.Window):
    def __init__(self, app):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.app = app
        self.config = app.config
        self.set_title("GlassDeck")
        w.add_class(self, "glassdeck")
        self.set_app_paintable(True)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.POPUP_MENU)
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        self._pane, self._corner, self._page_at, self._was = None, (0, 0), {}, None        # see _inlay
        self.glass = liquid.LiquidGlass(lambda: (self.apply_style(), self._sync_settings()))
        self.behind = wallpaper.Wallpaper(lambda: self.visible_now and self.apply_style())
        self.screen_at = (0, 0, 1920, 1080)
        self.composited = visual is not None and screen.is_composited()
        if visual is not None:
            self.set_visual(visual)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.KEY_PRESS_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK)
        self._corner_timer = 0
        self._corner_idx = -1
        self.connect("motion-notify-event", self._on_motion)
        self.connect("draw", self._draw)
        self.connect_after("draw", self._drawn)
        self.connect("button-press-event", self._on_button)
        self.watch_id = 0
        self.slid_up = 0
        self.connect("size-allocate", self._report_tab)
        frame.retract("glassdeck")
        self.connect("key-press-event", self._on_key)
        self._super_alone = self._shooting = False
        self._loose, self._tick = False, 0      # it let go of mouse and keys for a shortcut
        self._frost = [0.0, 0.0, 0]             # the frosted ground of the pages: from, to, since when
        self._beheld = None                     # how light the screen was where it opened, 0 to 1
        self._been, self._out, self._from = False, 0, None      # the pointer: was it here, for how long is it away
        self.connect("key-release-event", self._super_released)
        self.connect("map-event", lambda *a: GLib.idle_add(self._grab))

        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            screen, self.css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 10)

        self._dark_hold = False
        self._dark_hold_id = 0
        self.media = be.MediaPlayers()
        self.battery = be.Battery()
        self.visible_now = False
        self.anim_id = 0
        self.refresh_id = 0
        self.seat = None
        self.origin = (0, 0)
        self.art_cache = {}
        self.player_bus = None
        self._busy = set()           # toggles waiting for the system to settle

        self.set_brightness = Throttle(be.Brightness.set)
        self.set_volume = Throttle(be.Sound.set)
        self.set_mic = Throttle(be.Sound.mic_set)
        self.live = LiveUpdates(self._on_live)

        outer = Gtk.Box()
        outer.set_margin_top(MARGIN + 10)
        outer.set_margin_bottom(MARGIN + 10)
        outer.set_margin_start(MARGIN + 10)
        outer.set_margin_end(MARGIN + 10)
        # icons GlassDeck ships itself (e.g. Grayscale)
        Gtk.IconTheme.get_default().append_search_path(
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons"))
        self.bt_scanning, self.bt_scan_id, self.bt_reload_id = False, 0, 0
        self.bt_pairing, self.bt_msg = None, None
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self.stack.set_transition_duration(180)
        self.stack.set_vhomogeneous(False)
        self.stack.set_interpolate_size(True)
        self.stack.set_size_request(PANEL_WIDTH - 20, -1)
        self.stack.connect("notify::visible-child", lambda *a: self._fit())
        self.stack.connect("notify::visible-child", lambda *a: (
            self.stack.get_visible_child_name() != "bluetooth" and self._set_scan(False)))
        outer.pack_start(self.stack, True, True, 0)
        self.add(outer)

        self._scrollers = []        # (ScrolledWindow, height taken by what stays above it)
        self.stack.add_named(self._scroller(self._build_main(), 0), "main")
        self.stack.add_named(self._build_wifi(), "wifi")
        self.stack.add_named(self._build_bluetooth(), "bluetooth")
        self.stack.add_named(self._build_sound(), "sound")
        self.stack.add_named(self._build_mic(), "mic")
        self.stack.add_named(self._build_settings(), "settings")
        self.stack.add_named(self._build_edit(), "edit")
        self.stack.add_named(self._build_shot(), "shot")
        self.stack.add_named(self._build_filters(), "filters")
        self.stack.add_named(self._build_display(), "display")
        self.stack.add_named(self._build_shortcuts(), "shortcuts")
        for page in self.stack.get_children():
            page.connect("draw", self._page_drawn)
        self.stack.connect("notify::visible-child", lambda *a: (self._page_at.clear(), self._set_frost()))
        be.Displays.watch(lambda: self.visible_now
                          and self.stack.get_visible_child_name() == "display"
                          and self._load_display())
        self._apply_layout()

        self.apply_style()
        self.config.connect(self._config_changed)
        self._theme_timers, self._look = [], None
        be.Appearance.connect(self._theme_changed)
        # the theme itself changed (Cinnamon Settings, another tool…): follow it
        gtk_settings = Gtk.Settings.get_default()
        for prop in ("gtk-theme-name", "gtk-application-prefer-dark-theme"):
            gtk_settings.connect("notify::" + prop, self._theme_changed)

    # ================================================================ style
    def _theme_changed(self, *_):
        """Auto looks like the system theme, so restyle when it changes. GTK
        loads a big theme a little after the signal, so look again a few
        times and restyle whenever what we read has changed."""
        for _ms, t in self._theme_timers:
            GLib.source_remove(t)
        self._theme_timers = []

        def look(ms):
            self._theme_timers = [t for t in self._theme_timers if t[0] != ms]
            be.Appearance._theme_cache.clear()
            now = (be.Appearance.is_dark(), self.accent())
            if hasattr(self, "dark_tile") and not self._dark_hold:
                self.dark_tile.set_active(now[0])
            if self.config["appearance"] == "auto" and now != getattr(self, "_look", None):
                self._look = now
                self.apply_style()
            return False
        self._theme_timers = [(ms, GLib.timeout_add(ms, look, ms)) for ms in (350, 1000, 2500)]

    def effective_mode(self):
        mode = self.config["mode"]
        if not self.composited or frame.look():
            return "matte"     # no compositor -> no transparency possible; a tab of the screen frame is solid
        if mode == "liquid" and not self.glass.ready:
            return "matte"
        if mode == "glass" and not self.config["glass_in_dark"] and self.appearance() == "dark":
            return "matte"
        return mode

    def appearance(self):
        ap = self.config["appearance"]
        framed = frame.look()
        if framed:
            return "dark" if framed["dark"] else "light"
        if ap == "auto" and self.effective_mode() == "liquid":
            # the glass shows what is behind it, so that decides: light glass over a dark picture would only be fog
            light = self._beheld
            if light is None:
                light = self.behind.brightness((self.origin[0] + MARGIN, self.origin[1] + MARGIN, PANEL_WIDTH, 380), self.screen_at)
            if light is not None:
                return "dark" if light < 0.45 else "light"
        if ap == "auto":
            return "dark" if be.Appearance.is_dark() else "light"
        return ap

    def accent(self):
        """The accent colour: with Auto appearance the theme's own selection
        colour (unless you picked another accent), kept readable on the panel."""
        framed = frame.look()
        if framed:                          # the Frame theme: one accent for the whole shell
            return framed["accent_hex"]
        accent = self.config["accent"]
        if self.config["appearance"] != "auto" or accent.lower() != DEFAULT_ACCENT:
            return accent
        tc = be.Appearance.theme_colors()
        if not tc or not tc["accent"]:
            return accent
        r, g, b = (int(tc["accent"][i:i + 2], 16) for i in (1, 3, 5))
        if tc["dark"]:      # too dark an accent vanishes on a dark panel: lighten it
            lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
            if lum < 0.35:
                k = (0.35 - lum) / (1 - lum)
                r, g, b = (round(v + (255 - v) * k) for v in (r, g, b))
        return "#%02x%02x%02x" % (r, g, b)

    def text_factor(self):
        """Size of the panel's text relative to the design: the chosen percentage.
        The system text-scaling factor already scales every pt size in GTK, so when
        the panel should not follow it, take it back out."""
        f = self.config["text_scale"] / 100.0
        if not self.config["text_follow_system"]:
            sysf = be.text_scaling_factor()
            if sysf > 0:
                f /= sysf
        return f

    def apply_style(self):
        ap, accent = self.appearance(), self.accent()
        pal, mat = style.colors(self.effective_mode(), ap)
        w.set_theme(mat, pal["fg"], accent, ap == "dark", self.effective_mode() in ("glass", "liquid"),
                    self.effective_mode() == "liquid", self.glass.version >= 2)
        css = style.build_css(self.effective_mode(), ap, accent, self.text_factor(), frame.look() is not None)
        self.css.load_from_data(css.encode())
        be.Blur.set(self.effective_mode() == "glass", MARGIN, RADIUS)
        self.queue_draw()

    def _config_changed(self, key, value):
        if key == "slider_style":
            self._apply_slider_style()
        if key in ("mode", "appearance", "accent", "text_scale", "text_follow_system", "glass_in_dark"):
            self.apply_style()
            if key.startswith("text_"):
                self._fit()
                if key == "text_scale":
                    self.text_label.set_text("%d%%" % value)
        if key in ("mode", "appearance", "trigger", "dwell_seconds", "show_tray_icon"):
            self._sync_settings()
        if key == "liquid":
            self.queue_draw()
        if key in ("modules", "hidden"):
            self._apply_layout()
            if key == "modules":
                GLib.idle_add(lambda: (self._fill_edit(), False)[1])

    def _language_picked(self, combo):
        code = combo.get_active_id()
        if code and code != self.config["language"]:
            self.config.set("language", code)
            GLib.timeout_add(200, self.app.restart)     # texts are built once: start again

    def _apply_slider_style(self):
        thin = self.config["slider_style"] == "thin"
        for t in (self.bright_tile, self.sound_tile, self.mic_tile):
            t.set_thin(thin)
        if hasattr(self, "seg_slider"):
            self.seg_slider.set_value(self.config["slider_style"])

    # ============================================================= building
    def _build_main(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.main_box = box

        # --- row 1: connectivity  |  focus + two small toggles
        row = Gtk.Box(spacing=10, homogeneous=True)
        conn = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        w.add_class(conn, "tile")
        self.wifi_row = w.ConnRow(("network-wireless-signal-excellent-symbolic",
                                   "network-wireless-symbolic"), "Wi‑Fi",
                                  self._toggle_wifi, lambda: self.open_page("wifi"))
        self.bt_row = w.ConnRow(("bluetooth-active-symbolic", "bluetooth-symbolic"),
                                tr("Bluetooth"), self._toggle_bt,
                                lambda: self.open_page("bluetooth"))
        self.air_row = w.ConnRow(("airplane-mode-symbolic",), tr("Airplane Mode"),
                                 self._toggle_airplane)
        for r, ok in ((self.wifi_row, be.WiFi.available),
                      (self.bt_row, be.Bluetooth.available),
                      (self.air_row, True)):          # airplane: Edit Controls
            if ok:
                conn.pack_start(r, False, False, 0)
        conn.set_valign(Gtk.Align.FILL)
        row.pack_start(conn, True, True, 0)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.focus_tile = w.SmallToggleTile(("notifications-disabled-symbolic",
                                             "preferences-system-notifications-symbolic"),
                                            tr("Focus"), self._toggle_focus, vertical=False)
        self.focus_tile.set_vexpand(True)
        right.pack_start(self.focus_tile, True, True, 0)
        small = Gtk.Box(spacing=10, homogeneous=True)
        self.dark_tile = w.SmallToggleTile(("dark-mode-symbolic", "weather-clear-night-symbolic"),
                                           tr("Dark Mode"), self._toggle_dark)
        self.night_tile = w.SmallToggleTile(("night-light-symbolic", "redshift-status-on-symbolic",
                                             "weather-few-clouds-night-symbolic"),
                                            tr("Night Light"), self._toggle_night)
        small.pack_start(self.dark_tile, True, True, 0)
        small.pack_start(self.night_tile, True, True, 0)
        right.pack_start(small, False, False, 0)
        self.right_col, self.small_row = right, small
        row.pack_start(right, True, True, 0)
        box.pack_start(row, False, False, 0)

        # --- display + sound
        self.bright_tile = w.SliderTile(tr("Display"), ("display-brightness-symbolic",),
                                        self.set_brightness,
                                        on_more=lambda: self.open_page("display"))
        box.pack_start(self.bright_tile, False, False, 0)
        self.sound_tile = w.SliderTile(tr("Sound"), ("audio-volume-high-symbolic",),
                                       self._volume_changed, on_icon=self._toggle_mute,
                                       on_more=lambda: self.open_page("sound"))
        box.pack_start(self.sound_tile, False, False, 0)
        self.mic_tile = w.SliderTile(tr("Microphone"), ("audio-input-microphone-symbolic",),
                                     self._mic_changed, on_icon=self._toggle_mic_mute,
                                     on_more=lambda: self.open_page("mic"))
        box.pack_start(self.mic_tile, False, False, 0)
        self._apply_slider_style()

        # --- now playing
        self.np_tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        w.add_class(self.np_tile, "tile")
        np_top = Gtk.Box(spacing=6)
        self.np_tile.pack_start(np_top, False, False, 0)
        # art + titles form one button: click = jump to the app/tab that is playing
        self.np_open = Gtk.Button()
        self.np_open.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(self.np_open, "np-open")
        self.np_open.connect("clicked", self._open_player)
        open_box = Gtk.Box(spacing=10)
        self.np_open.add(open_box)
        self.np_art = AlbumArt()
        open_box.pack_start(self.np_art, False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        texts.set_valign(Gtk.Align.CENTER)
        self.np_title = w.label("", "title")
        self.np_artist = w.label("", "subtitle")
        texts.pack_start(self.np_title, False, False, 0)
        texts.pack_start(self.np_artist, False, False, 0)
        open_box.pack_start(texts, True, True, 0)
        np_top.pack_start(self.np_open, True, True, 0)
        ctrls = Gtk.Box(spacing=2)
        ctrls.set_valign(Gtk.Align.CENTER)
        self.np_play = None
        for icon, method in (("media-skip-backward-symbolic", "Previous"),
                             ("media-playback-start-symbolic", "PlayPause"),
                             ("media-skip-forward-symbolic", "Next")):
            b = Gtk.Button()
            b.set_relief(Gtk.ReliefStyle.NONE)
            w.add_class(b, "icon-btn")
            img = w.image((icon,), 18 if method == "PlayPause" else 14)
            b.add(img)
            b.connect("clicked", self._media_cmd, method)
            ctrls.pack_start(b, False, False, 0)
            if method == "PlayPause":
                self.np_play = img
        np_top.pack_start(ctrls, False, False, 0)
        # x: hide Now Playing until something starts playing again
        close = Gtk.Button()
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.set_valign(Gtk.Align.START)
        w.add_class(close, "icon-btn")
        w.add_class(close, "np-close")
        close.add(w.image(("window-close-symbolic",), 10))
        close.set_tooltip_text(tr("Hide until something plays"))
        close.connect("clicked", self._dismiss_media)
        np_top.pack_start(close, False, False, 0)
        # the playing app's own volume (its sound streams, not the system volume)
        self.np_vol = Gtk.Box(spacing=8)
        self.np_mute = Gtk.Button()
        self.np_mute.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(self.np_mute, "icon-btn")
        self.np_mute.set_tooltip_text(tr("Mute this app"))
        self.np_mute_img = w.image(("audio-volume-high-symbolic",), 14)
        self.np_mute.add(self.np_mute_img)
        self.np_mute.connect("clicked", self._media_mute)
        self.np_vol.pack_start(self.np_mute, False, False, 0)
        self.np_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.np_scale.set_draw_value(False)
        self.np_scale.set_valign(Gtk.Align.CENTER)
        w.add_class(self.np_scale, "small-scale")
        self.np_scale.connect("value-changed", self._media_volume)
        self.np_vol.pack_start(self.np_scale, True, True, 0)
        self.np_vol.set_no_show_all(True)
        self.np_tile.pack_start(self.np_vol, False, False, 0)
        self.np_streams, self.np_lock = [], False
        self.np_player_vol = False   # True: the slider drives the app's own (MPRIS) volume
        self.np_setter = Throttle(self._set_media_volume)
        self.np_dismissed, self.np_paused_since = None, False
        # the other players, folded away until asked for
        self.np_more = Gtk.Button()
        self.np_more.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(self.np_more, "flat-row")
        head = Gtk.Box(spacing=6)
        head.set_halign(Gtk.Align.CENTER)
        self.np_more_label = w.label("", "subtitle")
        self.np_more_arrow = w.image(("pan-down-symbolic",), 12)
        head.pack_start(self.np_more_label, False, False, 0)
        head.pack_start(self.np_more_arrow, False, False, 0)
        head.show_all()
        self.np_more.add(head)
        self.np_more.connect("clicked", self._toggle_players)
        self.np_more.set_no_show_all(True)
        self.np_tile.pack_start(self.np_more, False, False, 0)
        self.np_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.np_list.set_no_show_all(True)
        self.np_tile.pack_start(self.np_list, False, False, 0)
        self.np_expanded, self.np_others, self.np_others_drawn = False, [], None
        box.pack_start(self.np_tile, False, False, 0)

        # --- bottom modules
        grid = Gtk.Box(spacing=10, homogeneous=True)
        self.kbd_tile = w.ActionTile(("keyboard-brightness-symbolic",), tr("Keyboard Brightness"),
                                     self._toggle_kbd)
        grid.pack_start(self.kbd_tile, True, True, 0)
        self.caf_tile = w.ActionTile(("caffeine-cup-full-symbolic", "preferences-system-time-symbolic",
                                      "weather-clear-symbolic"),
                                     tr("Keep Awake (Caffeine)"), self._toggle_caffeine)
        grid.pack_start(self.caf_tile, True, True, 0)
        self.gray_tile = w.ActionTile(("glassdeck-grayscale-symbolic", "preferences-color-symbolic"),
                                      tr("Color Filters"), self._toggle_gray)
        # right-click: choose the filter (Grayscale, colour-blindness correction)
        self.gray_tile.connect("button-press-event", lambda t, ev: (
            ev.button == 3 and (self.open_page("filters"), True)[1]))
        grid.pack_start(self.gray_tile, True, True, 0)
        self.disp_tile = w.ActionTile(("video-display-symbolic", "preferences-desktop-display-symbolic"),
                                      tr("Displays: Duplicate, Extend, Projector…"),
                                      lambda *_: self.open_page("display"))
        grid.pack_start(self.disp_tile, True, True, 0)
        shot = w.ActionTile(("applets-screenshooter-symbolic", "camera-photo-symbolic"),
                            tr("Screenshot"), self._screenshot)
        grid.pack_start(shot, True, True, 0)
        shot.set_tooltip_text(tr("Screenshot  (right-click for more options)"))
        shot.connect("button-press-event", lambda t, ev: (
            ev.button == 3 and (self.open_page("shot") if be.Screenshot.available()
                                else self._screenshot(), True)[1]))
        lock = w.ActionTile(("system-lock-screen-symbolic",), tr("Lock Screen"),
                            lambda *_: (self.hide_panel(), be.lock_screen()))
        grid.pack_start(lock, True, True, 0)
        box.pack_start(grid, False, False, 0)
        self.shot_tile, self.lock_tile, self.actions_grid = shot, lock, grid

        # --- footer: battery + settings
        foot = Gtk.Box(spacing=6)
        w.add_class(foot, "bare")       # no tile behind it (matters in the Clear material)
        foot.set_margin_start(4)
        foot.set_margin_end(2)
        self.batt_icon = w.image(("battery-good-symbolic",), 16)
        self.batt_label = w.label("", "subtitle")
        self.batt_box = Gtk.Box(spacing=6)
        self.batt_box.pack_start(self.batt_icon, False, False, 0)
        self.batt_box.pack_start(self.batt_label, False, False, 0)
        foot.pack_start(self.batt_box, False, False, 0)
        gear = Gtk.Button()
        gear.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(gear, "flat-row")
        gb = Gtk.Box(spacing=5)
        gb.pack_start(w.label(tr("Edit GlassDeck…"), "subtitle"), False, False, 0)
        gear.add(gb)
        gear.connect("clicked", lambda *_: self.open_page("settings"))
        foot.pack_end(gear, False, False, 0)
        box.pack_start(foot, False, False, 0)

        # --- "Update available" bar (only when a newer release exists)
        self.update_bar = Gtk.Box(spacing=4)
        w.add_class(self.update_bar, "tile")
        ub = Gtk.Button()
        ub.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(ub, "flat-row")
        ubox = Gtk.Box(spacing=10)
        ubox.pack_start(w.image(("software-update-available-symbolic",
                                 "system-software-update-symbolic"), 16), False, False, 0)
        utexts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.update_bar_title = w.label(tr("Update available"), "title")
        w.add_class(self.update_bar_title, "accent")
        self.update_bar_sub = w.label("", "subtitle")
        utexts.pack_start(self.update_bar_title, False, False, 0)
        utexts.pack_start(self.update_bar_sub, False, False, 0)
        ubox.pack_start(utexts, True, True, 0)
        ub.add(ubox)
        ub.connect("clicked", lambda *_: self.app.start_update())
        self.update_bar_btn = ub
        self.update_bar.pack_start(ub, True, True, 0)
        close = Gtk.Button()
        close.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(close, "icon-btn")
        close.add(w.image(("window-close-symbolic",), 12))
        close.set_tooltip_text(tr("Hide until the next version"))
        close.set_valign(Gtk.Align.CENTER)
        close.connect("clicked", self._dismiss_update)
        self.update_bar.pack_end(close, False, False, 0)
        self.update_bar.show_all()
        self.update_bar.set_no_show_all(True)
        self.update_bar.hide()
        box.pack_start(self.update_bar, False, False, 0)

        self.signature = w.label("- I love you \u2764\ufe0f -", "signature bare", xalign=0.5)
        box.pack_start(self.signature, False, False, 0)

        self.sections = {"display": self.bright_tile, "sound": self.sound_tile,
                         "microphone": self.mic_tile, "media": self.np_tile,
                         "actions": self.actions_grid}
        self.items = {"airplane": self.air_row, "focus": self.focus_tile,
                      "dark_mode": self.dark_tile, "night_light": self.night_tile,
                      "keyboard": self.kbd_tile, "caffeine": self.caf_tile,
                      "grayscale": self.gray_tile, "displays": self.disp_tile,
                      "screenshot": self.shot_tile, "lock": self.lock_tile,
                      "battery": self.batt_box, "signature": self.signature}
        # what this machine can do at all (independent of Edit Controls)
        self.avail = {"airplane": be.Airplane.available,
                      "night_light": be.NightLight.available,
                      "grayscale": be.ColorFilter.available,
                      "displays": be.Displays.state() is not None,
                      "keyboard": be.Brightness.keyboard_available(),
                      "display": be.Brightness.screen_available(),
                      "sound": be.Sound.available,
                      "microphone": be.Sound.available and be.Sound.mic_get() is not None,
                      "battery": self.battery.get() is not None,
                      "focus": be.Focus.available,
                      "dark_mode": be.Appearance.available}
        return box

    # ======================================================== Edit Controls
    def module_on(self, mid):
        return self.avail.get(mid, True) and mid not in self.config["hidden"]

    @staticmethod
    def _show(widget, on):
        widget.set_no_show_all(not on)
        if on:
            widget.show_all()
        else:
            widget.hide()

    def _apply_layout(self):
        on = self.module_on
        for mid, wdg in self.items.items():
            self._show(wdg, on(mid))
        small = on("dark_mode") or on("night_light")
        self._show(self.small_row, small)
        self._show(self.right_col, small or on("focus"))
        for i, mid in enumerate(self.config["modules"]):
            self.main_box.reorder_child(self.sections[mid], 1 + i)
        for mid, wdg in self.sections.items():
            vis = on(mid)
            if mid == "actions":
                vis = vis and any(on(x) for x in ("keyboard", "caffeine", "grayscale",
                                                   "displays", "screenshot", "lock"))
            elif mid == "media":
                vis = vis and self.player_bus is not None and self.np_dismissed is None
            self._show(wdg, vis)
        if self.visible_now:
            self._fit()

    def _scroller(self, child, above):
        """Scrolls child once it is taller than the screen leaves room for."""
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_propagate_natural_height(True)
        scroller.add(child)
        self._scrollers.append((scroller, above))
        return scroller

    def _scroll_below_header(self, page):
        """Keep a page's header and separator in place and scroll the rest, so
        nothing is cut off on low screens."""
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=page.get_spacing())
        body.set_margin_end(14)                 # keeps the scrollbar clear of the switches
        w.add_class(page, "scrolled")           # scrollbar sits nearer the edge
        for child in page.get_children()[2:]:
            page.remove(child)
            body.pack_start(child, False, False, 0)
        page.pack_start(self._scroller(body, 76), True, True, 0)
        return page

    def _limit_height(self, workarea_height):
        room = workarea_height - 2 * EDGE_GAP - 20      # 20: the margins inside the panel
        for scroller, above in self._scrollers:
            scroller.set_min_content_height(-1)         # never above the maximum
            scroller.set_max_content_height(max(160, room - above))
            scroller.get_vadjustment().set_value(0)

    def _build_edit(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        w.add_class(page, "tile")
        head = Gtk.Box(spacing=6)
        back = Gtk.Button()
        back.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(back, "icon-btn")
        back.add(w.image(("go-previous-symbolic",), 14))
        back.connect("clicked", lambda *_: self.open_page("settings"))
        head.pack_start(back, False, False, 0)
        head.pack_start(w.label(tr("Edit Controls"), "heading"), True, True, 0)
        reset = Gtk.Button()
        reset.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(reset, "flat-row")
        reset.add(w.label(tr("Reset"), "subtitle"))
        reset.connect("clicked", lambda *_: (self.config.set("modules", list(SECTIONS)),
                                             self.config.set("hidden", [])))
        head.pack_end(reset, False, False, 0)
        page.pack_start(head, False, False, 0)
        page.pack_start(Gtk.Separator(), False, False, 0)
        page.pack_start(w.label(tr("MODULES"), "section"), False, False, 0)
        self.edit_modules = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        page.pack_start(self.edit_modules, False, False, 0)
        page.pack_start(w.label(tr("CONTROLS"), "section"), False, False, 0)
        self.edit_items = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        page.pack_start(self.edit_items, False, False, 0)
        self._fill_edit()
        return self._scroll_below_header(page)

    def _edit_row(self, mid, movable, index=0, count=0):
        row = Gtk.Box(spacing=8)
        sw = Gtk.Switch()
        sw.set_valign(Gtk.Align.CENTER)
        sw.set_active(mid not in self.config["hidden"])
        sw.set_sensitive(self.avail.get(mid, True))
        sw.connect("state-set", lambda s, st, m=mid: (self._set_hidden(m, not st), False)[1])
        row.pack_start(sw, False, False, 0)
        text = LABELS.get(mid, mid)
        if not self.avail.get(mid, True):
            text += tr("  (not available)")
        row.pack_start(w.label(text), True, True, 0)
        if movable:
            for icon, delta, tip in (("go-up-symbolic", -1, tr("Move up")),
                                     ("go-down-symbolic", 1, tr("Move down"))):
                b = Gtk.Button()
                b.set_relief(Gtk.ReliefStyle.NONE)
                w.add_class(b, "icon-btn")
                b.add(w.image((icon,), 12))
                b.set_tooltip_text(tip)
                b.set_sensitive(0 <= index + delta < count)
                b.connect("clicked", lambda *_, m=mid, d=delta: self._move_module(m, d))
                row.pack_start(b, False, False, 0)
        return row

    def _fill_edit(self):
        for box in (self.edit_modules, self.edit_items):
            for c in box.get_children():
                c.destroy()
        order = self.config["modules"]
        for i, mid in enumerate(order):
            self.edit_modules.pack_start(self._edit_row(mid, True, i, len(order)),
                                         False, False, 0)
        for mid in ITEMS:
            self.edit_items.pack_start(self._edit_row(mid, False), False, False, 0)
        self.edit_modules.show_all()
        self.edit_items.show_all()
        if self.visible_now:
            self._fit()

    def _set_hidden(self, mid, hide):
        hidden = [h for h in self.config["hidden"] if h != mid]
        if hide:
            hidden.append(mid)
        self.config.set("hidden", hidden)

    def _move_module(self, mid, delta):
        order = list(self.config["modules"])
        i = order.index(mid)
        j = i + delta
        if 0 <= j < len(order):
            order[i], order[j] = order[j], order[i]
            self.config.set("modules", order)

    def _page(self, title, with_switch=None, footer=None):
        """Detail page skeleton: header(back, title, switch) + list + footer."""
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        w.add_class(page, "tile")
        head = Gtk.Box(spacing=6)
        back = Gtk.Button()
        back.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(back, "icon-btn")
        back.add(w.image(("go-previous-symbolic",), 14))
        back.set_tooltip_text(tr("Back"))
        back.connect("clicked", lambda *_: self.open_page("main"))
        head.pack_start(back, False, False, 0)
        head.pack_start(w.label(title, "heading"), True, True, 0)
        switch = None
        if with_switch:
            switch = Gtk.Switch()
            switch.set_valign(Gtk.Align.CENTER)
            switch.connect("state-set", lambda s, st: (with_switch(st), False)[1])
            head.pack_end(switch, False, False, 0)
        page.pack_start(head, False, False, 0)
        page.pack_start(Gtk.Separator(), False, False, 0)
        status = w.label("", "subtitle")
        status.set_no_show_all(True)
        page.pack_start(status, False, False, 0)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_propagate_natural_height(True)
        scroller.set_max_content_height(330)
        lst = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        scroller.add(lst)
        page.pack_start(scroller, True, True, 0)
        if footer:
            page.pack_start(Gtk.Separator(), False, False, 0)
            text, action = footer
            fb = Gtk.Button()
            fb.set_relief(Gtk.ReliefStyle.NONE)
            w.add_class(fb, "flat-row")
            fb.add(w.label(text))
            fb.connect("clicked", lambda *_: (action(), self.hide_panel()))
            page.pack_start(fb, False, False, 0)
        page.switch, page.list, page.status, page.scroller = switch, lst, status, scroller
        return page

    def _build_wifi(self):
        self.wifi_page = self._page("Wi‑Fi", self._toggle_wifi,
                                    (tr("Network Settings…"), lambda: be.open_settings("network")))
        self.wifi_pw_for = None
        return self.wifi_page

    def _build_bluetooth(self):
        def bt_settings():
            if be.have("blueman-manager"):
                be.spawn(["blueman-manager"])
            else:
                be.open_settings("bluetooth")
        self.bt_page = self._page(tr("Bluetooth"), self._toggle_bt,
                                  (tr("Bluetooth Settings…"), bt_settings))
        return self.bt_page

    def _build_sound(self):
        self.app_rows, self._sound_sig, self.app_setters = {}, None, {}
        self.sound_page = self._page(tr("Sound"), None,
                                     (tr("Sound Settings…"), lambda: be.open_settings("sound")))
        return self.sound_page

    def _build_mic(self):
        self.mic_page = self._page(tr("Microphone"), None,
                                   (tr("Sound Settings…"), lambda: be.open_settings("sound")))
        return self.mic_page

    def _build_shot(self):
        page = self._page(tr("Screenshot"), None,
                          (tr("Open Screenshots Folder"),
                           lambda: be.spawn(["xdg-open", be.Screenshot.folder()])))
        for icons, text, kind in (
                (("video-display-symbolic", "computer-symbolic"), tr("Entire Screen"), "screen"),
                (("focus-windows-symbolic", "window-new-symbolic", "view-restore-symbolic"),
                 tr("Window"), "window"),
                (("edit-select-all-symbolic", "image-crop-symbolic", "zoom-fit-best-symbolic"),
                 tr("Selection"), "area")):
            page.list.pack_start(w.ListRow(icons, text, lambda k=kind: self._take_shot(k)),
                                 False, False, 0)
        note = w.label(tr("Saved to the screenshots folder and copied to the clipboard.") if not self.config["snip_editor"]
                       else tr("Selection opens the editor: draw, then copy, save or pin."), "subtitle")
        note.set_margin_start(8)
        page.list.pack_start(note, False, False, 4)
        return page

    def _build_filters(self):
        page = self._page(tr("Color Filters"), self._filter_switch)
        self._scrollers.append((page.scroller, 76))     # as tall as it needs, where the screen allows
        self.filter_rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        page.list.pack_start(self.filter_rows, False, False, 0)
        # the kinds of CRT, two in a row; only there while that filter is chosen
        self.crt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.crt_box.set_margin_start(8)
        self.crt_box.set_margin_end(8)
        self.crt_box.set_margin_top(6)
        kinds, now = be.ColorFilter.CRTS, be.ColorFilter.state()["crt"]
        self.crt_pairs = [w.Segmented(kinds[i:i + 2] if i else kinds[:1], now, self._crt_pick)
                          for i in [0] + list(range(1, len(kinds), 2))]
        for pair in self.crt_pairs:
            pair.set_homogeneous(True)
            self.crt_box.pack_start(pair, False, False, 0)
        # how wide the game's pixels are on the screen: only the blended kind needs it
        self.pixel_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        head = Gtk.Box(spacing=6)
        head.set_margin_start(8)
        head.set_margin_end(8)
        head.set_margin_top(6)
        head.pack_start(w.label(tr("Size of the game's pixels"), "title"), True, True, 0)
        self.pixel_val = w.label("", "subtitle")
        head.pack_end(self.pixel_val, False, False, 0)
        self.pixel_box.pack_start(head, False, False, 0)
        self.pixel_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 16, 0.25)
        self.pixel_scale.set_draw_value(False)
        self.pixel_scale.set_margin_start(4)
        self.pixel_scale.set_margin_end(4)
        self.pixel_scale.connect("value-changed", self._pixel_size)
        self.pixel_box.pack_start(self.pixel_scale, False, False, 0)
        self._pixel_save = 0
        for box in (self.crt_box, self.pixel_box):
            box.show_all()
            box.set_no_show_all(True)
            page.list.pack_start(box, False, False, 0)
        head = Gtk.Box(spacing=6)
        head.set_margin_start(8)
        head.set_margin_end(8)
        head.set_margin_top(6)
        head.pack_start(w.label(tr("Intensity"), "title"), True, True, 0)
        self.filter_pct = w.label("", "subtitle")
        head.pack_end(self.filter_pct, False, False, 0)
        page.list.pack_start(head, False, False, 0)
        self.filter_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 10, 100, 5)
        self.filter_scale.set_draw_value(False)
        self.filter_scale.set_margin_start(4)
        self.filter_scale.set_margin_end(4)
        self.filter_scale.connect("value-changed", self._filter_strength)
        page.list.pack_start(self.filter_scale, False, False, 0)
        note = self.filter_note = w.label("", "subtitle", ellipsize=False)
        note.set_line_wrap(True)
        note.set_max_width_chars(40)
        note.set_margin_start(8)
        note.set_margin_end(8)
        page.list.pack_start(note, False, False, 6)
        self.filter_page, self._filter_lock, self._filter_save = page, False, 0
        return page

    def _load_filters(self):
        st = be.ColorFilter.state()
        self._set_switch(self.filter_page, st["on"])
        for c in self.filter_rows.get_children():
            c.destroy()
        for mode, title, sub in be.ColorFilter.MODES:
            sel = mode == st["mode"]
            self.filter_rows.pack_start(w.ListRow(
                ("video-display-symbolic",) if mode == "crt" else
                ("glassdeck-grayscale-symbolic", "preferences-color-symbolic"), title,
                lambda m=mode: self._filter_pick(m), active=sel and st["on"],
                trailing=("object-select-symbolic",) if sel else None, subtitle=sub),
                False, False, 0)
        self.filter_rows.show_all()
        for pair in self.crt_pairs:
            pair.set_value(st["crt"])
        self.crt_box.set_visible(st["mode"] == "crt")
        blend = st["mode"] == "crt" and st["crt"] == "blend"
        self.pixel_box.set_visible(blend)
        self.filter_note.set_text(
            tr("Stripes in old games melt into see-through water and shadows. Drag the size until they do; "
               "far left suits most full-screen games.") if blend else
            tr("Looks best in retro games, full screen too. It gives the graphics card a little more to do.")
            if st["mode"] == "crt" else
            tr("Correction moves colours that look alike apart so they are "
               "easier to tell. Display calibration is not touched."))
        self._filter_lock = True
        if not self.pixel_scale.has_grab():
            self.pixel_scale.set_value(st["pixel"] or 1)
        self._pixel_text()
        if not self.filter_scale.has_grab():
            self.filter_scale.set_value(round(st["strength"] * 100))
        self._filter_lock = False
        self.filter_pct.set_text("%d%%" % round(self.filter_scale.get_value()))
        self._fit()

    def _filter_set(self, **kw):
        try:
            be.ColorFilter.set(**kw)
        except (OSError, GLib.Error):
            pass
        self._update_gray()

    def _filter_switch(self, on):
        if getattr(self, "_lock_switch", False):
            return
        self._filter_set(on=on)
        self._load_filters()

    def _filter_pick(self, mode):
        self._filter_set(on=True, mode=mode)    # picking a filter turns it on
        self._load_filters()

    def _crt_pick(self, kind):
        self._filter_set(on=True, mode="crt", crt=kind)
        self._load_filters()

    def _pixel_text(self):
        size = round(self.pixel_scale.get_value() * 4) / 4     # the far left is "automatic"
        self.pixel_val.set_text(tr("Auto") if size < 1.25 else "%g px" % size)

    def _pixel_size(self, scale):
        self._pixel_text()
        if self._filter_lock:
            return
        if self._pixel_save:
            GLib.source_remove(self._pixel_save)

        def save():
            self._pixel_save = 0
            size = round(scale.get_value() * 4) / 4
            self._filter_set(pixel=size if size >= 1.25 else 0)
            return False
        self._pixel_save = GLib.timeout_add(120, save)

    def _filter_strength(self, scale):
        self.filter_pct.set_text("%d%%" % (round(scale.get_value() / 5) * 5))
        if self._filter_lock:
            return
        # write at most every 120 ms while dragging
        if self._filter_save:
            GLib.source_remove(self._filter_save)

        def save():
            self._filter_save = 0
            self._filter_set(strength=round(scale.get_value() / 5) * 5 / 100.0)
            return False
        self._filter_save = GLib.timeout_add(120, save)

    # ------------------------------------------------------- shortcut actions
    def toggle_filter(self, mode):
        st = be.ColorFilter.state()
        self._filter_set(on=not (st["on"] and st["mode"] == mode), mode=mode)
        if self.stack.get_visible_child_name() == "filters":
            self._load_filters()

    def do_action(self, action):
        note = None
        if action == "dark" and be.Appearance.available:
            be.Appearance.set_dark(not be.Appearance.is_dark())
        elif action == "night" and be.NightLight.available:
            be.NightLight.set_enabled(not be.NightLight.enabled())
        elif action == "focus" and be.Focus.available:
            on = not be.Focus.enabled()
            if not on:
                be.Focus.set_enabled(False)
            note = (tr("Focus on") if on else tr("Focus off"),
                    tr("Notifications are hidden") if on else tr("Notifications are shown"))
            if on:      # show the note first, or Focus would hide it
                GLib.timeout_add(2500, lambda: (be.Focus.set_enabled(True), False)[1])
        elif action == "awake":
            on = self.app.toggle_caffeine()
            note = (tr("Keep Awake on") if on else tr("Keep Awake off"),
                    tr("The screen stays on") if on else tr("The screen can sleep again"))
        if note:
            be.spawn(["notify-send", "-a", "GlassDeck", "-t", "2000", "-i", "glassdeck"] + list(note))
        GLib.timeout_add(300, lambda: (self.refresh(), False)[1])

    def _own_key(self, event):
        """GlassDeck's own shortcuts while the panel holds the keyboard."""
        action = shortcuts.action_for(event)
        if not action:
            return False
        if action == "panel":
            self.hide_panel()
        elif action == "displays":
            self.open_page("display")
        elif action == "filter":
            self._toggle_gray()
        elif action == "snip":
            self.snip(keep_panel=True)
        elif action in ("dark", "night", "focus", "awake"):
            self.do_action(action)
        else:
            self.toggle_filter(action)
        return True

    # ----------------------------------------------------- Shortcuts page
    def _build_shortcuts(self):
        page = self._page(tr("Keyboard Shortcuts"))
        page.status.set_line_wrap(True)
        page.status.set_max_width_chars(40)
        page.status.set_ellipsize(0)       # Pango.EllipsizeMode.NONE
        self.keys_page, self._capturing = page, None
        return page

    def _load_shortcuts(self, status=None):
        have = shortcuts.current()
        rows, group = [], None
        for ident, grp, title, _args, _suggested in shortcuts.ACTIONS:
            if grp != group:
                group = grp
                rows.append(self._section(grp))
            waiting = self._capturing == ident
            row = Gtk.Button()
            row.set_relief(Gtk.ReliefStyle.NONE)
            w.add_class(row, "flat-row")
            box = Gtk.Box(spacing=8)
            box.set_margin_end(6)           # room for the overlay scrollbar
            box.pack_start(w.label(title), True, True, 0)
            keys = w.label(tr("Press keys…") if waiting else shortcuts.label(have.get(ident)),
                           "subtitle", ellipsize=False)
            if waiting:
                w.add_class(keys, "accent")
            box.pack_end(keys, False, False, 0)
            row.add(box)
            row.connect("clicked", lambda _b, i=ident: self._capture_start(i))
            rows.append(row)
        rows.append(self._section(tr("Screenshots")))
        names = {("screen", False): tr("Whole screen"), ("area", False): tr("Area"),
                 ("window", False): tr("Window")}
        for accel, kind, clip in be.Screenshot.shortcuts():
            if (kind, clip) in names and shortcuts.parse(accel):
                line = Gtk.Box(spacing=8)
                line.set_margin_start(8)
                line.set_margin_end(8)
                line.pack_start(w.label(names[(kind, clip)]), True, True, 0)
                line.pack_end(w.label(shortcuts.label(accel), "subtitle", ellipsize=False),
                              False, False, 0)
                rows.append(line)
        for text, action in ((tr("Use suggested shortcuts"), self._keys_suggested),
                             (tr("Remove all GlassDeck shortcuts"), self._keys_clear),
                             (tr("Cinnamon keyboard settings…"), self._keys_system)):
            b = Gtk.Button()
            b.set_relief(Gtk.ReliefStyle.NONE)
            w.add_class(b, "flat-row")
            b.add(w.label(text, "accent"))
            b.connect("clicked", lambda _b, a=action: a())
            rows.append(b)
        self._fill(self.keys_page, rows, status or (
            tr("Press the new shortcut. Esc cancels, Backspace removes it.")
            if self._capturing else
            tr("Click an action to set its shortcut. They work with the panel closed.")))

    def _capture_start(self, ident):
        self._capturing = None if self._capturing == ident else ident
        self._load_shortcuts()

    def _capture_key(self, event):
        ident = self._capturing
        if event.keyval == Gdk.KEY_Escape:
            self._capturing = None
            return self._load_shortcuts()
        if event.keyval == Gdk.KEY_BackSpace and not event.state & shortcuts.MODS:
            shortcuts.assign(ident, None)
            self._capturing = None
            return self._load_shortcuts()
        accel = shortcuts.accel_from_event(event)
        if accel is None:
            return                      # still holding only Ctrl / Super…
        if not accel:
            return self._load_shortcuts(tr("Add Ctrl, Alt or Super to the key."))
        taken = shortcuts.conflict(accel, ident)
        if taken:
            return self._load_shortcuts(tr("%s is already used by “%s”. Try another.")
                                        % (shortcuts.label(accel), taken))
        shortcuts.assign(ident, accel)
        self._capturing = None
        self._load_shortcuts()

    def _keys_suggested(self):
        self._capturing = None
        skipped = shortcuts.assign_suggested()
        self._load_shortcuts(tr("Already taken, not set: %s.") % ", ".join(skipped)
                             if skipped else None)

    def _keys_clear(self):
        self._capturing = None
        shortcuts.remove_all()
        self._load_shortcuts()

    def _keys_system(self):
        be.open_settings("keyboard")
        self.hide_panel()

    def _build_display(self):
        page = self._page(tr("Displays"), footer=(tr("Display Settings…"),
                                               lambda: be.open_settings("display")))
        page.status.set_line_wrap(True)
        page.status.set_max_width_chars(40)
        page.status.set_ellipsize(0)       # Pango.EllipsizeMode.NONE
        self.display_page = page
        return page

    def _load_display(self):
        state = be.Displays.state()
        screens = be.Displays.screens(state) if state else []
        cur = be.Displays.current(state) if state else None
        many = len(screens) > 1
        rows = []
        for mode, title, sub in be.Displays.MODES:
            sel = mode == cur
            icon = {"builtin": "computer-symbolic", "mirror": "view-mirror-symbolic",
                    "extend": "view-dual-symbolic", "external": "video-display-symbolic"}[mode]
            rows.append(w.ListRow((icon, "video-display-symbolic"), title,
                                  (lambda m=mode: self._display_pick(m)) if many else (lambda: None),
                                  active=sel, trailing=("object-select-symbolic",) if sel else None,
                                  subtitle=sub, dim=not many))
        if not state:
            status = tr("Display settings are not available.")
        elif not many:
            status = tr("Only one screen is connected. Plug in a monitor or projector.")
        else:
            status = tr("Connected: ") + ", ".join(s[1] for s in screens)
        self._fill(self.display_page, rows, status)

    def _display_pick(self, mode):
        def done(err):
            if isinstance(err, Exception):
                err = str(err) or tr("Couldn't change the displays.")
            if err:
                be.spawn(["notify-send", "-a", "GlassDeck", "-i", "video-display",
                          tr("Couldn't change the displays"), err])
        # the panel holds the keyboard; hide it so Cinnamon's
        # "Keep these display settings?" dialog can be answered
        self.hide_panel(then=lambda: be.in_thread(be.Displays.apply, done, mode))

    def snip(self, keep_panel=False):
        """Area screenshot with the editor. The panel is hidden first (a moment
        to fade) unless the screenshot should have it in the picture."""
        from . import snip as _snip
        if getattr(self, "_snip_on", False):
            return
        frozen_with_panel = keep_panel and self.visible_now
        self._snip_on = True        # from now on, not only once the screen is frozen

        def go():
            def closed():
                self._snip_on, self._snip_win = False, None
            win = None
            try:
                win = _snip.start(self.app, closed)
            finally:                # never leave the panel thinking a capture is up
                if not win:
                    self._snip_on = False
            if win:
                self._snip_win = win
                if frozen_with_panel:
                    self.hide_panel()       # it is in the frozen picture already
            return False
        if frozen_with_panel:
            self._ungrab()
            GLib.timeout_add(30, go)
        elif self.visible_now:
            self.hide_panel()
            GLib.timeout_add(350, go)       # let it fade out of the picture
        else:
            GLib.timeout_add(10, go)        # freeze the screen as it is now

    def _show_folder(self):
        self.folder_label.set_text(be.Screenshot.folder().replace(os.path.expanduser("~"), "~", 1))

    def _set_folder(self, path):
        self.config.set("save_folder", path)
        self._show_folder()

    def _choose_folder(self):
        dlg = Gtk.FileChooserDialog(title=tr("Save screenshots in…"),
                                    action=Gtk.FileChooserAction.SELECT_FOLDER)
        dlg.add_buttons(tr("Cancel"), Gtk.ResponseType.CANCEL, tr("Choose"), Gtk.ResponseType.OK)
        dlg.set_keep_above(True)
        dlg.set_current_folder(be.Screenshot.folder())
        if dlg.run() == Gtk.ResponseType.OK and dlg.get_filename():
            self._set_folder(dlg.get_filename())
        dlg.destroy()

    def _take_shot(self, kind):
        if kind == "area" and self.config["snip_editor"]:
            return self.snip()
        self.hide_panel()
        # let the panel fade out first so it isn't in the picture
        GLib.timeout_add(350, lambda: (be.Screenshot.capture(kind, self._shot_done), False)[1])

    def _shot_done(self, path, clip_only=False):
        if not path:
            return
        try:
            pix = GdkPixbuf.Pixbuf.new_from_file(path)
            clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clip.set_image(pix)
            clip.store()
        except GLib.Error:
            pass
        if clip_only:
            try:
                os.remove(path)
            except OSError:
                pass
            be.spawn(["notify-send", "-a", "GlassDeck", "-i", "camera-photo", tr("Screenshot copied"),
                      tr("Copied to the clipboard")])
            return
        be.spawn(["notify-send", "-a", "GlassDeck", "-i", path, tr("Screenshot saved"),
                  os.path.basename(path) + tr(" · copied to the clipboard")])

    def _build_settings(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        w.add_class(page, "tile")
        head = Gtk.Box(spacing=6)
        back = Gtk.Button()
        back.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(back, "icon-btn")
        back.add(w.image(("go-previous-symbolic",), 14))
        back.connect("clicked", lambda *_: self.open_page("main"))
        head.pack_start(back, False, False, 0)
        head.pack_start(w.label("GlassDeck", "heading"), True, True, 0)
        page.pack_start(head, False, False, 0)
        page.pack_start(Gtk.Separator(), False, False, 0)

        def section(text):
            page.pack_start(w.label(text.upper(), "section"), False, False, 0)

        cfg = self.config
        self.seg_mode = w.Segmented([(m, tr(MODE_NAMES[m])) for m in MODES],
                                    cfg["mode"], lambda v: cfg.set("mode", v))
        self.mode_note = w.label("", "subtitle", ellipsize=False)
        self.mode_note.set_line_wrap(True)
        self.mode_note.set_max_width_chars(40)
        if len(MODES) > 1:      # only Solid for now: no point showing a 1-way choice
            section(tr("Material (experimental)"))
            page.pack_start(self.seg_mode, False, False, 0)
            page.pack_start(self.mode_note, False, False, 0)
            self.glass_dark_row = Gtk.Box(spacing=8)
            self.glass_dark_row.pack_start(w.label(tr("Use Frosted in dark mode")), True, True, 0)
            gsw = Gtk.Switch()
            gsw.set_active(cfg["glass_in_dark"])
            gsw.set_valign(Gtk.Align.CENTER)
            gsw.connect("state-set", lambda s, st: (cfg.set("glass_in_dark", st), False)[1])
            self.glass_dark_row.pack_end(gsw, False, False, 0)
            self.sw_glass_dark = gsw
            page.pack_start(self.glass_dark_row, False, False, 0)
            self.glass_dark_row.show_all()      # children first, then the row can toggle
            self.glass_dark_row.set_no_show_all(True)
            self.liquid_rows = self._liquid_rows()
            page.pack_start(self.liquid_rows, False, False, 0)

        section(tr("Language"))
        self.lang_combo = Gtk.ComboBoxText()
        for code, name in LANGUAGES:
            self.lang_combo.append(code, name or tr("System language"))
        self.lang_combo.set_active_id(cfg["language"])
        self.lang_combo.connect("changed", self._language_picked)
        page.pack_start(self.lang_combo, False, False, 0)

        section(tr("Appearance"))
        self.seg_ap = w.Segmented([("auto", tr("Auto")), ("light", tr("Light")), ("dark", tr("Dark"))],
                                  cfg["appearance"], lambda v: cfg.set("appearance", v))
        page.pack_start(self.seg_ap, False, False, 0)

        section(tr("Text size"))
        trow = Gtk.Box(spacing=8)
        small_a = w.label("A", "subtitle")
        trow.pack_start(small_a, False, False, 0)
        self.text_scale_w = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 80, 140, 5)
        self.text_scale_w.set_draw_value(False)
        self.text_scale_w.set_value(cfg["text_scale"])
        self.text_scale_w.connect("value-changed",
                                  lambda s: cfg.set("text_scale", int(round(s.get_value()))))
        w.add_class(self.text_scale_w, "small-scale")
        trow.pack_start(self.text_scale_w, True, True, 0)
        trow.pack_start(w.label("A", "heading"), False, False, 0)
        # the value, which is also the way back to 100 %
        reset = Gtk.Button()
        w.add_class(reset, "flat-row")
        self.text_label = Gtk.Label(label="%d%%" % cfg["text_scale"])
        self.text_label.set_width_chars(5)
        reset.add(self.text_label)
        reset.connect("clicked", lambda *_: self.text_scale_w.set_value(100))
        trow.pack_end(reset, False, False, 0)
        page.pack_start(trow, False, False, 0)
        frow = Gtk.Box(spacing=8)
        frow.pack_start(w.label(tr("Scale with system text size")), True, True, 0)
        fsw = Gtk.Switch()
        fsw.set_active(cfg["text_follow_system"])
        fsw.set_valign(Gtk.Align.CENTER)
        fsw.connect("state-set", lambda s, st: (cfg.set("text_follow_system", st), False)[1])
        frow.pack_end(fsw, False, False, 0)
        page.pack_start(frow, False, False, 0)

        section(tr("Sliders"))
        self.seg_slider = w.Segmented([("thick", tr("Thick")), ("thin", tr("Thin"))],
                                      cfg["slider_style"],
                                      lambda v: cfg.set("slider_style", v))
        page.pack_start(self.seg_slider, False, False, 0)

        section(tr("Open with top-right corner"))
        self.seg_trig = w.Segmented([("hotcorner", tr("Instant")), ("dwell", tr("Hold")),
                                     ("off", tr("Off"))],
                                    cfg["trigger"], lambda v: cfg.set("trigger", v))
        page.pack_start(self.seg_trig, False, False, 0)
        drow = Gtk.Box(spacing=8)
        self.dwell_label = w.label("", "subtitle")
        self.dwell_label.set_width_chars(13)
        drow.pack_start(self.dwell_label, False, False, 0)
        self.dwell_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.5, 5.0, 0.1)
        self.dwell_scale.set_draw_value(False)
        self.dwell_scale.set_value(cfg["dwell_seconds"])
        self.dwell_scale.connect("value-changed",
                                 lambda s: cfg.set("dwell_seconds", round(s.get_value(), 1)))
        w.add_class(self.dwell_scale, "small-scale")
        drow.pack_start(self.dwell_scale, True, True, 0)
        self.dwell_row = drow
        page.pack_start(drow, False, False, 0)

        def switch_row(text, active, cb):
            r = Gtk.Box(spacing=8)
            r.pack_start(w.label(text), True, True, 0)
            sw = Gtk.Switch()
            sw.set_active(active)
            sw.set_valign(Gtk.Align.CENTER)
            sw.connect("state-set", lambda s, st: (cb(st), False)[1])
            r.pack_end(sw, False, False, 0)
            page.pack_start(r, False, False, 0)
            return sw

        page.pack_start(Gtk.Separator(), False, False, 0)
        self.sw_tray = switch_row(tr("Show icon in panel"), cfg["show_tray_icon"],
                                  lambda st: cfg.set("show_tray_icon", st))
        self.sw_login = switch_row(tr("Open at login"), self.app.autostart_enabled(),
                                   self.app.set_autostart)
        self.sw_leave = switch_row(tr("Close when the pointer leaves"), cfg["close_on_leave"],
                                   lambda st: cfg.set("close_on_leave", st))
        self.sw_full = switch_row(tr("Ignore corner in full-screen apps"),
                                  cfg["ignore_fullscreen"],
                                  lambda st: cfg.set("ignore_fullscreen", st))
        edit_btn = Gtk.Button()
        edit_btn.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(edit_btn, "flat-row")
        eb = Gtk.Box(spacing=6)
        eb.pack_start(w.label(tr("Edit Controls…")), True, True, 0)
        eb.pack_end(w.image(("go-next-symbolic",), 12), False, False, 0)
        edit_btn.add(eb)
        edit_btn.connect("clicked", lambda *_: self.open_page("edit"))
        page.pack_start(edit_btn, False, False, 0)
        if shortcuts.available():
            keys_btn = Gtk.Button()
            keys_btn.set_relief(Gtk.ReliefStyle.NONE)
            w.add_class(keys_btn, "flat-row")
            kb = Gtk.Box(spacing=6)
            kb.pack_start(w.label(tr("Keyboard Shortcuts…")), True, True, 0)
            kb.pack_end(w.image(("go-next-symbolic",), 12), False, False, 0)
            keys_btn.add(kb)
            keys_btn.connect("clicked", lambda *_: self.open_page("shortcuts"))
            page.pack_start(keys_btn, False, False, 0)

        # browser extension: jump to the exact tab from Now Playing (shelved)
        ext = Gtk.Box(spacing=8)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        texts.pack_start(w.label("Browser tab switching"), False, False, 0)
        self.ext_status = w.label("", "subtitle")
        texts.pack_start(self.ext_status, False, False, 0)
        ext.pack_start(texts, True, True, 0)
        ext_btn = Gtk.Button()
        ext_btn.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(ext_btn, "flat-row")
        ext_btn.add(w.label("Set up…"))
        ext_btn.set_tooltip_text("Open the extension folder – load it in "
                                 "chrome://extensions → Developer mode → Load unpacked")
        ext_btn.connect("clicked", self._open_extension_folder)
        ext.pack_end(ext_btn, False, False, 0)
        if self.app.bridge is not None:
            page.pack_start(Gtk.Separator(), False, False, 0)
            page.pack_start(ext, False, False, 0)

        # Cinnamon's own top-right hot corner would fire first – offer to turn it off
        self.clash = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        note = w.label(tr("Cinnamon's own top-right hot corner is on and will fire "
                       "before GlassDeck."), "subtitle", ellipsize=False)
        note.set_line_wrap(True)
        note.set_max_width_chars(40)
        self.clash.pack_start(note, False, False, 0)
        fix = Gtk.Button()
        fix.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(fix, "pill")
        fix.add(w.label(tr("Turn off Cinnamon's top-right corner"), xalign=0.5))
        fix.connect("clicked", self._disable_cinnamon_corner)
        self.clash.pack_start(fix, False, False, 0)
        self.clash.set_no_show_all(True)
        page.pack_start(self.clash, False, False, 0)

        # where screenshots are saved
        section(tr("Screenshots"))
        frow = Gtk.Box(spacing=6)
        self.folder_label = w.label("", "subtitle", ellipsize=True)
        frow.pack_start(self.folder_label, True, True, 0)
        for text, fn in ((tr("Default"), lambda *_: self._set_folder("")),
                         (tr("Choose…"), lambda *_: self._choose_folder())):
            b = Gtk.Button()
            b.set_relief(Gtk.ReliefStyle.NONE)
            w.add_class(b, "pill")
            b.add(w.label(text, xalign=0.5))
            b.connect("clicked", fn)
            frow.pack_end(b, False, False, 0)
        page.pack_start(frow, False, False, 0)
        self._show_folder()
        self.sw_snip = switch_row(tr("Area screenshots open the editor"), cfg["snip_editor"],
                                  lambda st: cfg.set("snip_editor", st))

        # updates: a hand-installed .deb gets none from the Update Manager
        section(tr("Updates"))
        self.sw_updates = switch_row(tr("Check for updates daily"), cfg["check_updates"],
                                     lambda st: cfg.set("check_updates", st))
        urow = Gtk.Box(spacing=8)
        self.update_label = w.label("", "subtitle", ellipsize=False)
        self.update_label.set_line_wrap(True)
        self.update_label.set_max_width_chars(28)
        urow.pack_start(self.update_label, True, True, 0)
        self.update_btn = Gtk.Button()
        self.update_btn.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(self.update_btn, "pill")
        self.update_btn_label = w.label(tr("Check Now"), xalign=0.5)
        self.update_btn.add(self.update_btn_label)
        self.update_btn.connect("clicked", self._update_clicked)
        urow.pack_end(self.update_btn, False, False, 0)
        page.pack_start(urow, False, False, 0)

        page.pack_start(Gtk.Separator(), False, False, 0)
        quit_btn = Gtk.Button()
        quit_btn.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(quit_btn, "flat-row")
        quit_btn.add(w.label(tr("Quit GlassDeck")))
        quit_btn.connect("clicked", lambda *_: self.app.quit())
        page.pack_start(quit_btn, False, False, 0)
        self._sync_settings()
        return self._scroll_below_header(page)

    def _open_extension_folder(self, *_):
        folder = getattr(self.app, "ext_dir", None)
        if folder:
            self.hide_panel()
            be.spawn(["xdg-open", folder])

    def _update_clicked(self, *_):
        if getattr(self.app, "update_info", None):
            self.app.start_update()
            return
        self.app.check_updates(force=True)
        self.sync_update()

    def _dismiss_update(self, *_):
        info = getattr(self.app, "update_info", None)
        if info:
            be.Updates.dismiss(info["version"])
        self.sync_update()

    def sync_update(self):
        """Bottom bar + Settings row: is there a newer GlassDeck?"""
        if not hasattr(self, "update_label"):
            return
        info = getattr(self.app, "update_info", None)
        busy = getattr(self.app, "_update_busy", False)
        installing = getattr(self.app, "update_installing", False)
        bar = bool(info) and not be.Updates.dismissed(info["version"])
        if bar:
            self.update_bar_title.set_text(tr("Updating…") if installing else tr("Update available"))
            self.update_bar_sub.set_text(tr("GlassDeck %s · click to install") % info["version"])
            self.update_bar_btn.set_sensitive(not installing)
        if bar != self.update_bar.get_visible():
            self.update_bar.set_visible(bar)
            self._fit()
        if info:
            self.update_label.set_text(tr("GlassDeck %s is available (you have %s).")
                                       % (info["version"], __version__))
            self.update_btn_label.set_text(tr("Updating…") if installing else tr("Update Now"))
            self.update_btn.set_sensitive(not installing)
            return
        else:
            if busy:
                text = tr("Checking…")
            elif getattr(self.app, "update_error", False):
                text = tr("Couldn't reach GitHub. You have %s.") % __version__
            elif be.Updates.state().get("checked"):
                text = tr("GlassDeck %s is up to date.") % __version__
            else:
                text = "GlassDeck %s" % __version__
            self.update_label.set_text(text)
            self.update_btn_label.set_text(tr("Check Now"))
        self.update_btn.set_sensitive(not busy)

    def _liquid_rows(self):
        """The settings of Liquid Glass, shown while it is the material."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        now, scales = liquid.clean(self.config["liquid"]), {}
        sliders = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)

        def keep(follow):
            self.config.set("liquid", {**{k: v for k, v in now.items() if v != liquid.MIST[k]}, **liquid.chosen(follow)})

        def moved(key, value):
            now[key] = int(value)
            keep(False)
        line = Gtk.Box(spacing=8)
        line.pack_start(w.label(tr("Follow MacMint"), "subtitle", ellipsize=False), True, True, 0)
        self.sw_follow = Gtk.Switch(active=liquid.follows(self.config["liquid"]), valign=Gtk.Align.CENTER)
        self.sw_follow.set_tooltip_text(tr("Uses the look set in MacMint Settings, Liquid Glass"))
        line.pack_end(self.sw_follow, False, False, 0)
        box.pack_start(line, False, False, 0)
        self.own_glass = sliders
        sliders.show_all()
        sliders.set_no_show_all(True)
        sliders.set_visible(not self.sw_follow.get_active())

        def followed(switch, _p):
            if switch.get_active() != liquid.follows(self.config["liquid"]):
                keep(switch.get_active())
            sliders.set_visible(not switch.get_active())
            if self.visible_now:
                self._fit()
        self.sw_follow.connect("notify::active", followed)
        for key, title in liquid.TITLES:
            row = Gtk.Box(spacing=8)
            w.add_class(row, "thin")
            row.pack_start(w.label(tr(title), "subtitle", ellipsize=False), True, True, 0)
            scale = scales[key] = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
            scale.set_draw_value(False)
            scale.set_size_request(130, -1)
            scale.set_value(now[key])
            number = w.label("%d%%" % now[key], "subtitle")
            number.set_width_chars(5)
            scale.connect("value-changed", lambda s, k=key, n=number: (n.set_text("%d%%" % s.get_value()), moved(k, s.get_value())))
            row.pack_end(number, False, False, 0)
            row.pack_end(scale, False, False, 0)
            row.show_all()
            sliders.pack_start(row, False, False, 0)
        reset = Gtk.Button(label=tr("Reset"))
        w.add_class(reset, "flat-row")
        reset.set_halign(Gtk.Align.END)
        reset.connect("clicked", lambda *_: [scales[k].set_value(v) for k, v in liquid.MIST.items()])
        reset.show_all()
        sliders.pack_start(reset, False, False, 0)
        box.pack_start(sliders, False, False, 0)
        box.show_all()
        box.set_no_show_all(True)
        return box

    def _sync_settings(self):
        cfg = self.config
        if not hasattr(self, "seg_mode"):
            return
        self.sync_update()
        if self.sw_updates.get_active() != cfg["check_updates"]:
            self.sw_updates.set_active(cfg["check_updates"])
        bridge = getattr(self.app, "bridge", None)
        names = bridge.connected_browsers() if bridge else []
        if names:
            self.ext_status.set_text(tr("Connected: ") + ", ".join(n.capitalize() for n in names))
        elif bridge is not None and bridge.error:
            self.ext_status.set_text("Unavailable (%s)" % bridge.error[:40])
        else:
            self.ext_status.set_text("Extension not connected")
        self.seg_mode.set_value(cfg["mode"])
        self.seg_ap.set_value(cfg["appearance"])
        self.seg_trig.set_value(cfg["trigger"])
        notes = {
            "glass": tr("The desktop and windows behind blur live, under an even shade."),
            "liquid": tr("Soft blurred glass; its edge bends what is behind."),
            "clear": tr("No panel background: only the tiles float over the desktop."),
            "matte": tr("Solid, opaque surface – best legibility."),
        }
        text = notes.get(cfg["mode"], "")
        if cfg["mode"] == "liquid" and not self.glass.ready:
            text = tr("Liquid Glass needs MacMint and rests on a low battery: Solid is shown until then.")
        if not self.composited and cfg["mode"] != "matte":
            text += tr(" (No compositor running – showing Solid.)")
        self.mode_note.set_text(text)
        if hasattr(self, "glass_dark_row"):
            self.sw_glass_dark.set_active(cfg["glass_in_dark"])
            self.sw_follow.set_active(liquid.follows(cfg["liquid"]))    # "Apply to all" in MacMint Settings
            show, rows = cfg["mode"] == "glass", cfg["mode"] == "liquid"
            if show != self.glass_dark_row.get_visible() or rows != self.liquid_rows.get_visible():
                self.glass_dark_row.set_visible(show)
                self.liquid_rows.set_visible(rows)
                if self.visible_now:
                    self._fit()         # the page got taller or shorter
        self.dwell_label.set_text(tr("Hold for %.1f s") % cfg["dwell_seconds"])
        self.dwell_row.set_sensitive(cfg["trigger"] == "dwell")
        clash = cfg["trigger"] != "off" and be.CinnamonHotCorner.top_right_enabled()
        self.clash.set_no_show_all(False)
        if clash:
            self.clash.show_all()
        else:
            self.clash.hide()
        self.clash.set_no_show_all(True)

    def _disable_cinnamon_corner(self, *_):
        be.CinnamonHotCorner.disable_top_right()
        self._sync_settings()

    # ================================================================ pages
    def open_page(self, name):
        if name == "wifi":
            self._set_switch(self.wifi_page, self.wifi_row.toggle.active)
            self._load_wifi(rescan=False, then_rescan=True)
        elif name == "bluetooth":
            self._set_switch(self.bt_page, self.bt_row.toggle.active)
            self._load_bt()
        elif name == "sound":
            self._sound_sig = None
            self._load_outputs()
        elif name == "mic":
            self._load_inputs()
        elif name == "edit":
            self._fill_edit()
        elif name == "settings":
            self._sync_settings()
        elif name == "filters":
            self._load_filters()
        elif name == "display":
            self._load_display()
        elif name == "shortcuts":
            self._capturing = None
            self._load_shortcuts()
        self.stack.set_visible_child_name(name)

    def _fit(self):
        """Resize the popup to its *natural* size (popups never shrink on their
        own, and resize(1, 1) would clamp scrollable lists to their minimum)."""
        def do():
            # a scroller guesses its child's height without the width, which cuts
            # off wrapped text: ask for the height at the real width instead
            for scroller, _above in self._scrollers:
                scroller.set_min_content_height(-1)
                child = scroller.get_child()
                width = scroller.get_allocated_width()
                _m, tall = child.get_preferred_height_for_width(
                    width if width > 1 else PANEL_WIDTH - 20)
                scroller.set_min_content_height(min(tall, scroller.get_max_content_height()))
            _min, nat = self.get_preferred_size()
            self.resize(PANEL_WIDTH + 2 * MARGIN, nat.height)
            self.queue_draw()
            return False
        GLib.idle_add(do)
        # the stack interpolates its height while sliding: follow it so the window
        # shrinks/grows with the page instead of jumping at the end
        for ms in range(30, 260, 30):
            GLib.timeout_add(ms, do)
        GLib.timeout_add(280, do)

    def _fill(self, page, rows, status=None):
        for c in page.list.get_children():
            c.destroy()
        for r in rows:
            page.list.pack_start(r, False, False, 0)
        page.list.show_all()
        if status:
            page.status.set_text(status)
            page.status.show()
        else:
            page.status.hide()
        self._fit()

    def _set_switch(self, page, on):
        # _lock_switch stops the resulting state-set from toggling the radio again
        if page.switch is not None and page.switch.get_active() != on:
            self._lock_switch = True
            page.switch.set_active(on)
            self._lock_switch = False

    # ---------------------------------------------------------------- Wi-Fi
    def _load_wifi(self, rescan=False, then_rescan=False, quiet=False):
        """Show the cached scan at once, optionally follow with a fresh scan."""
        page = self.wifi_page
        if not quiet:
            # show the network we're on straight away; the list follows
            wi = getattr(self, "_last_wifi", None) or {}
            if wi.get("enabled") and wi.get("ssid"):
                net = {"ssid": wi["ssid"], "active": True, "secure": False, "known": True}
                self._fill(page, [w.ListRow(("network-wireless-signal-excellent-symbolic",
                                             "network-wireless-symbolic"), wi["ssid"],
                                            lambda n=net: self._wifi_pick(n), active=True)])
            else:
                self._fill(page, [], tr("Searching…"))

        def done(res):
            if isinstance(res, Exception):
                self._fill(page, [], tr("Could not list networks."))
                return
            enabled, nets, vpns, eths = res
            self._set_switch(page, enabled)
            extras = self._network_extras(vpns, eths)
            if not enabled:
                if quiet and self.stack.get_visible_child_name() != "wifi":
                    return
                self._fill(page, extras, tr("Wi‑Fi is off."))
                return
            rows = []
            for n in nets:
                icon = ("network-wireless-signal-excellent-symbolic" if n["signal"] > 75 else
                        "network-wireless-signal-good-symbolic" if n["signal"] > 50 else
                        "network-wireless-signal-ok-symbolic" if n["signal"] > 25 else
                        "network-wireless-signal-weak-symbolic", "network-wireless-symbolic")
                trailing = ("network-wireless-encrypted-symbolic", "changes-prevent-symbolic") \
                    if n["secure"] else None
                rows.append(w.ListRow(icon, n["ssid"], lambda n=n: self._wifi_pick(n),
                                      active=n["active"], trailing=trailing))
                if self.wifi_pw_for == n["ssid"]:
                    rows.append(self._password_box(n["ssid"]))
            if quiet and self.stack.get_visible_child_name() != "wifi":
                return
            self._fill(page, rows + extras, None if rows else
                       (tr("Searching…") if then_rescan else tr("No networks found.")))
            if then_rescan:
                self._load_wifi(rescan=True, quiet=True)

        be.in_thread(lambda: (be.WiFi.enabled(), be.WiFi.networks(rescan),
                              be.Network.vpns(), be.Network.ethernet()), done)

    def _section(self, text):
        lb = w.label(text.upper(), "section")
        lb.set_margin_top(8)
        lb.set_margin_start(8)
        return lb

    def _network_extras(self, vpns, eths):
        """VPN + Ethernet rows (what the Cinnamon network applet offered)."""
        rows = []
        if eths:
            rows.append(self._section(tr("Ethernet")))
            for e in eths:
                sub = (tr("Connected") + (" · " + e["connection"] if e["connection"] else "")
                       if e["connected"] else
                       tr("Cable unplugged") if not e["plugged"] else tr("Disconnected"))
                rows.append(w.SwitchRow(("network-wired-symbolic",), tr("Ethernet (%s)") % e["device"],
                                        sub, e["connected"],
                                        lambda on, d=e["device"]: self._net_action(
                                            be.Network.set_ethernet, d, on),
                                        sensitive=e["plugged"]))
        if vpns:
            rows.append(self._section("VPN"))
            for v in vpns:
                rows.append(w.SwitchRow(("network-vpn-symbolic",), v["name"],
                                        tr("Connected") if v["active"] else None, v["active"],
                                        lambda on, u=v["uuid"]: self._net_action(
                                            be.Network.set_vpn, u, on)))
        return rows

    def _net_action(self, func, key, on):
        page = self.wifi_page
        page.status.set_text(tr("Connecting…") if on else tr("Disconnecting…"))
        page.status.show()

        def done(res):
            ok, msg = (False, "") if isinstance(res, Exception) else res
            if not ok:
                page.status.set_text(tr("Failed. %s") % (msg.splitlines()[-1] if msg else ""))
                page.status.get_style_context().add_class("error")
                GLib.timeout_add(3000, lambda: (
                    page.status.get_style_context().remove_class("error"),
                    self._load_wifi(quiet=True), False)[2])
                return
            self._load_wifi(quiet=True)
            self.refresh({"wifi"})
        be.in_thread(func, done, key, on)

    def _password_box(self, ssid):
        box = Gtk.Box(spacing=6)
        box.set_margin_start(44)
        box.set_margin_end(6)
        box.set_margin_bottom(4)
        entry = Gtk.Entry()
        entry.set_visibility(False)
        entry.set_placeholder_text(tr("Password"))
        entry.set_hexpand(True)
        entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "view-reveal-symbolic")
        entry.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY, tr("Hold to show the password"))
        entry.set_icon_activatable(Gtk.EntryIconPosition.SECONDARY, True)

        def peek(on):                           # the eye shows the password only while it is held down
            entry.set_visibility(on)
            entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY,
                                          "view-conceal-symbolic" if on else "view-reveal-symbolic")
        entry.connect("icon-press", lambda *_: peek(True))
        entry.connect("icon-release", lambda *_: peek(False))
        entry.connect("focus-out-event", lambda *_: peek(False))
        join = Gtk.Button()
        join.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(join, "pill")
        join.add(w.label(tr("Join"), xalign=0.5))

        def go(*_):
            pw = entry.get_text()
            if pw:
                self.wifi_pw_for = None
                self._wifi_connect(ssid, pw)
        entry.connect("activate", go)
        join.connect("clicked", go)
        box.pack_start(entry, True, True, 0)
        box.pack_start(join, False, False, 0)
        GLib.idle_add(lambda: (entry.grab_focus(), False)[1])
        return box

    def _wifi_pick(self, net):
        if net["active"]:
            be.in_thread(be.WiFi.disconnect, lambda r: self._load_wifi())
            self._fill(self.wifi_page, [], tr("Disconnecting…"))
            return
        if net["secure"] and not net["known"]:
            self.wifi_pw_for = None if self.wifi_pw_for == net["ssid"] else net["ssid"]
            self._load_wifi()
            return
        self._wifi_connect(net["ssid"], None)

    def _wifi_connect(self, ssid, password):
        page = self.wifi_page
        self._fill(page, [], tr("Connecting to “%s”…") % ssid)

        def done(res):
            if isinstance(res, Exception) or not res[0]:
                msg = "" if isinstance(res, Exception) else res[1]
                page.status.set_text(tr("Could not join “%s”. %s") % (ssid, msg.splitlines()[-1]
                                                                   if msg else ""))
                page.status.get_style_context().add_class("error")
                GLib.timeout_add(2500, lambda: (
                    page.status.get_style_context().remove_class("error"),
                    self._load_wifi(), False)[2])
                return
            self._load_wifi()
            self.refresh()
        be.in_thread(be.WiFi.connect, done, ssid, password)

    # ------------------------------------------------------------ Bluetooth
    def _load_bt(self, quiet=False):
        page = self.bt_page
        if not quiet:
            # connected devices straight away; the rest follows
            bt = getattr(self, "_last_bt", None) or {}
            conn = [d for d in bt.get("connected", []) if isinstance(d, dict)]
            if bt.get("enabled") and conn:
                self._fill(page, [w.ListRow(be.Bluetooth.icon_for(d), be.Bluetooth.describe(d),
                                            lambda d=d: self._bt_pick(d), active=True)
                                  for d in conn])
            else:
                self._fill(page, [], tr("Loading devices…"))

        def done(res):
            if isinstance(res, Exception):
                self._fill(page, [], tr("Bluetooth is unavailable."))
                return
            on, devs = res
            self._set_switch(page, on)
            if not on:
                self._fill(page, [], tr("Bluetooth is off."))
                return
            devs, found = devs
            rows = []
            for d in devs:
                rows.append(w.ListRow(be.Bluetooth.icon_for(d), be.Bluetooth.describe(d),
                                      lambda d=d: self._bt_pick(d), active=d["connected"]))
            if not rows:
                rows.append(self._note(tr("No paired devices.")))
            # nearby devices (only while scanning: the list goes stale otherwise)
            if self.bt_scanning or self.bt_pairing:
                rows.append(self._section(tr("Other Devices")))
                for d in found:
                    pairing = self.bt_pairing == d["path"]
                    rows.append(w.ListRow(be.Bluetooth.icon_for(d),
                                          d["name"] + (tr(" · Pairing…") if pairing else ""),
                                          lambda d=d: self._bt_pair(d), dim=pairing))
                if not found:
                    rows.append(self._note(tr("Searching…")))
            rows.append(self._scan_button())
            msg, self.bt_msg = self.bt_msg, None
            self._fill(page, rows, msg)

        def gather():
            on = be.Bluetooth.enabled()
            if not on:
                return False, ([], [])
            objs = be.Bluetooth._objects()
            if objs is None:
                return True, (be.Bluetooth.devices(), [])
            return True, (be.Bluetooth.parse_devices(objs), be.Bluetooth.discovered(objs))

        be.in_thread(gather, done)

    def _note(self, text):
        lb = w.label(text, "subtitle")
        lb.set_margin_start(8)
        lb.set_margin_top(4)
        lb.set_margin_bottom(4)
        return lb

    def _scan_button(self):
        b = Gtk.Button()
        b.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(b, "flat-row")
        box = Gtk.Box(spacing=8)
        if self.bt_scanning:
            sp = Gtk.Spinner()
            sp.start()
            box.pack_start(sp, False, False, 0)
            box.pack_start(w.label(tr("Stop Scanning")), False, False, 0)
        else:
            box.pack_start(w.image(("view-refresh-symbolic",), 14), False, False, 0)
            box.pack_start(w.label(tr("Scan for Devices")), False, False, 0)
        b.add(box)
        b.set_margin_top(4)
        b.connect("clicked", lambda *_: self._set_scan(not self.bt_scanning))
        return b

    SCAN_SECONDS = 30

    def _set_scan(self, on):
        if self.bt_scan_id:
            GLib.source_remove(self.bt_scan_id)
            self.bt_scan_id = 0
        if on == self.bt_scanning:
            return
        self.bt_scanning = on
        if on:
            # stop by itself after a while, like Bluetooth settings does
            self.bt_scan_id = GLib.timeout_add_seconds(
                self.SCAN_SECONDS, lambda: (setattr(self, "bt_scan_id", 0),
                                            self._set_scan(False), False)[2])

        def done(ok):
            if on and ok is not True:
                self.bt_scanning = False
                self.bt_msg = tr("Couldn't start scanning.")
            if self.stack.get_visible_child_name() == "bluetooth":
                self._load_bt(quiet=True)
        be.in_thread(be.Bluetooth.set_discovery, done, on)

    def _bt_pair(self, dev):
        if self.bt_pairing:
            return
        self.bt_pairing = dev["path"]
        self._set_scan(False)          # scanning slows pairing down
        self._load_bt(quiet=True)

        def done(res):
            ok, msg = (False, tr("Couldn't pair with the device.")) \
                if isinstance(res, Exception) else res
            self.bt_pairing = None
            self.bt_msg = (msg or None) if ok else "%s: %s" % (dev["name"], msg)
            if self.stack.get_visible_child_name() == "bluetooth":
                self._load_bt(quiet=True)
            self.refresh({"bt"})
        be.in_thread(be.Bluetooth.pair, done, dev["path"])

    def _bt_pick(self, dev):
        self._fill(self.bt_page, [], (tr("Disconnecting from %s…") if dev["connected"]
                                      else tr("Connecting to %s…")) % dev["name"])
        be.in_thread(be.Bluetooth.set_connected,
                     lambda r: (self._load_bt(), self.refresh()),
                     dev["mac"], not dev["connected"])

    # -------------------------------------------------------- Sound outputs
    def _load_outputs(self):
        page = self.sound_page

        def done(res):
            outs, apps = ([], []) if isinstance(res, Exception) else res
            sig = (tuple((o["name"], o["active"]) for o in outs),
                   tuple((a["index"], a["name"], a["media"]) for a in apps))
            if sig == self._sound_sig:
                # same devices and streams: update in place (keeps sliders draggable)
                for a in apps:
                    row = self.app_rows.get(a["index"])
                    if row is not None:
                        row.update(a["volume"], a["muted"])
                return
            self._sound_sig = sig
            rows = [self._section(tr("Output"))]
            rows += [w.ListRow(("audio-speakers-symbolic", "audio-card-symbolic"), o["label"],
                               lambda o=o: self._pick_output(o["name"]), active=o["active"])
                     for o in outs]
            self.app_rows = {}
            if apps:
                rows.append(self._section(tr("Applications")))
                for a in apps:
                    idx = a["index"]
                    if idx not in self.app_setters:
                        self.app_setters[idx] = Throttle(
                            lambda v, i=idx: be.Sound.app_set(i, v))
                    row = w.AppVolumeRow(a["icon"], a["name"], a["media"], a["volume"],
                                         a["muted"], self.app_setters[idx],
                                         lambda i=idx: be.in_thread(be.Sound.app_toggle_mute,
                                                                    None, i))
                    self.app_rows[idx] = row
                    rows.append(row)
            self._fill(page, rows, None if outs else tr("No outputs found."))
        be.in_thread(lambda: (be.Sound.outputs(), be.Sound.apps()), done)

    def _pick_output(self, name):
        be.in_thread(be.Sound.set_output, lambda r: (self._load_outputs(), self.refresh()), name)

    def _load_inputs(self):
        page = self.mic_page

        def done(ins):
            if isinstance(ins, Exception):
                ins = []
            rows = [w.ListRow(("audio-input-microphone-symbolic",), i["label"],
                              lambda i=i: self._pick_input(i["name"]), active=i["active"])
                    for i in ins]
            self._fill(page, rows, None if rows else tr("No microphones found."))
        be.in_thread(be.Sound.inputs, done)

    def _pick_input(self, name):
        be.in_thread(be.Sound.set_input, lambda r: (self._load_inputs(), self.refresh()), name)

    # ============================================================== toggles
    def _settle(self, key, ms=2500):
        """Ignore refreshes for `key` while the system applies our change."""
        self._busy.add(key)
        GLib.timeout_add(ms, lambda: (self._busy.discard(key), self.refresh(), False)[2])

    def _toggle_wifi(self, on):
        if getattr(self, "_lock_switch", False):
            return
        self.wifi_row.update(on, tr("Turning on…") if on else tr("Off"))
        self._settle("wifi", 3500)
        be.in_thread(be.WiFi.set_enabled,
                     lambda r: self.stack.get_visible_child_name() == "wifi"
                     and GLib.timeout_add(1500, lambda: (self._load_wifi(True), False)[1]), on)

    def _toggle_bt(self, on):
        if getattr(self, "_lock_switch", False):
            return
        self.bt_row.update(on, tr("On") if on else tr("Off"))
        self._settle("bt", 3500)
        be.in_thread(be.Bluetooth.set_enabled,
                     lambda r: self.stack.get_visible_child_name() == "bluetooth"
                     and self._load_bt(), on)

    def _toggle_airplane(self, on):
        self.air_row.update(on, tr("On") if on else tr("Off"))
        self._settle("air", 3000)
        self._settle("wifi", 3000)
        self._settle("bt", 3000)
        be.in_thread(be.Airplane.set_enabled, None, on)

    def _toggle_focus(self, on):
        be.Focus.set_enabled(on)
        self.focus_tile.set_active(on, tr("Do Not Disturb") if on else tr("Off"))

    def _toggle_dark(self, on):
        """The theme takes a moment to load, so until it has the tile keeps showing
        what was asked for instead of flipping back to the still-old theme."""
        self._dark_hold = True
        if getattr(self, "_dark_hold_id", 0):
            GLib.source_remove(self._dark_hold_id)
            self._dark_hold_id = 0

        def release():
            self._dark_hold_id = 0
            self._dark_hold = False
            be.Appearance._theme_cache.clear()
            self.dark_tile.set_active(be.Appearance.is_dark())
            self._theme_changed()           # restyle the panel itself to the new theme
            return False

        def finished():
            # the theme needs a moment to load after the last setting is written
            if self._dark_hold_id:
                GLib.source_remove(self._dark_hold_id)
            self._dark_hold_id = GLib.timeout_add(1200, release)
        be.Appearance.set_dark(on, finished)
        # safety net if the switch never reports back
        self._dark_hold_id = GLib.timeout_add(60000, release)

    def _toggle_night(self, on):
        be.NightLight.set_enabled(on)
        self._update_night()

    def _toggle_gray(self, *_):
        first = not os.path.exists(be.ColorFilter.STATE) and not os.path.exists(be.ColorFilter.LEGACY)
        self._filter_set(on=not be.ColorFilter.enabled())
        if first and self.visible_now:
            self.open_page("filters")   # first time: show that there is more than grayscale

    def _update_gray(self):
        st = be.ColorFilter.state()
        w.set_class(self.gray_tile, "on", st["on"])
        name = be.ColorFilter.title(st["mode"], st["crt"])
        self.gray_tile.set_tooltip_text(
            (tr("Color Filters: %s") % name if st["on"] else tr("Color Filters (%s)") % name)
            + tr("\nRight-click to choose a filter"))

    def _toggle_kbd(self, tile):
        cur = be.Brightness.keyboard_get() or 0
        be.Brightness.keyboard_set(0 if cur > 0 else 100)
        w.set_class(tile, "on", cur == 0)

    def _toggle_caffeine(self, tile):
        on = self.app.toggle_caffeine()
        w.set_class(tile, "on", on)
        tile.set_tooltip_text(tr("Keep Awake: on") if on else tr("Keep Awake (Caffeine)"))

    def _screenshot(self, *_):
        # left click: straight to the capture screen (like Flameshot); the options
        # (whole screen, window, selection) are one right-click away
        if self.config["snip_editor"]:
            return self.snip()
        if be.Screenshot.available():
            self.open_page("shot")
            return
        self.hide_panel()
        GLib.timeout_add(350, lambda: (be.screenshot(), False)[1])

    def _volume_changed(self, value):
        self._update_volume_icon(value, False)
        self.set_volume(value)

    def _toggle_mute(self):
        be.Sound.toggle_mute()
        vol, muted = be.Sound.get()
        self._update_volume_icon(vol, muted)

    def _update_volume_icon(self, vol, muted):
        if muted or vol == 0:
            name = "audio-volume-muted-symbolic"
        elif vol < 34:
            name = "audio-volume-low-symbolic"
        elif vol < 67:
            name = "audio-volume-medium-symbolic"
        else:
            name = "audio-volume-high-symbolic"
        self.sound_tile.set_icon((name,))

    def _mic_changed(self, value):
        self._update_mic_icon(value, False)
        self.set_mic(value)

    def _toggle_mic_mute(self):
        be.Sound.mic_toggle_mute()
        st = be.Sound.mic_get()
        if st:
            self._update_mic_icon(*st)

    def _update_mic_icon(self, vol, muted):
        names = (("microphone-sensitivity-muted-symbolic", "microphone-disabled-symbolic",
                  "audio-input-microphone-muted-symbolic")
                 if muted or vol == 0 else ("audio-input-microphone-symbolic",))
        self.mic_tile.set_icon(names)

    def _open_player(self, _btn=None, bus=None, title=""):
        if not bus:
            bus, title = self.player_bus, getattr(self, "player_title", "")
        if not bus:
            return
        # release our pointer/keyboard grab first so the WM can focus the player
        self.hide_panel()
        GLib.timeout_add(150, lambda: (be.in_thread(self.media.raise_player, None,
                                                    bus, title), False)[1])

    def _dismiss_media(self, *_):
        self.np_dismissed = (self.player_bus, getattr(self, "player_title", ""))
        self.np_paused_since = False
        self._show(self.np_tile, False)
        self._fit()

    def _set_media_volume(self, v):
        if self.np_player_vol:
            self.media.set_player_volume(self.player_bus, v / 100.0)
        else:
            be.MediaPlayers.set_volume(self.np_streams, v)

    def _media_volume(self, scale):
        if not self.np_lock:
            self.np_setter(int(scale.get_value()))
            self._media_vol_icon(int(scale.get_value()), False)

    def _media_mute(self, *_):
        streams = list(self.np_streams)
        be.in_thread(lambda: [be.Sound.app_toggle_mute(a["index"]) for a in streams],
                     lambda r: self._refresh_media())

    def _media_vol_icon(self, vol, muted):
        name = ("audio-volume-muted-symbolic" if muted or vol == 0 else
                "audio-volume-low-symbolic" if vol < 34 else
                "audio-volume-medium-symbolic" if vol < 67 else "audio-volume-high-symbolic")
        self.np_mute_img.set_from_icon_name(w.icon_name(name, "audio-volume-high-symbolic"),
                                            Gtk.IconSize.MENU)
        self.np_mute_img.set_pixel_size(14)

    def _toggle_players(self, *_):
        self.np_expanded = not self.np_expanded
        self._show_others(self.np_others)
        self._fit()

    def _show_others(self, others):
        """The "other players" line and, when unfolded, one row for each."""
        self.np_others = others
        open_ = self.np_expanded and bool(others)
        drawn = (open_, tuple((p["bus"], p["title"], p["artist"], p["playing"], p["art"])
                              for p in others))
        if drawn == self.np_others_drawn:
            return False
        self.np_others_drawn = drawn
        self.np_more_label.set_text(tr("Other players (%d)") % len(others))
        self.np_more_arrow.set_from_icon_name(
            w.icon_name("pan-up-symbolic" if open_ else "pan-down-symbolic", "pan-down-symbolic"),
            Gtk.IconSize.MENU)
        self.np_more.set_visible(bool(others))
        for child in self.np_list.get_children():
            child.destroy()
        for p in others if open_ else []:
            row = self._player_row(p)
            row.show_all()
            self.np_list.pack_start(row, False, False, 0)
        self.np_list.set_visible(open_)
        return True

    def _player_row(self, p):
        row = Gtk.Box(spacing=6)
        jump = Gtk.Button()
        jump.set_relief(Gtk.ReliefStyle.NONE)
        w.add_class(jump, "np-open")
        jump.set_tooltip_text(tr("Open %s") % p["app"])
        jump.connect("clicked", lambda *_: self._open_player(None, p["bus"], p["title"]))
        inner = Gtk.Box(spacing=8)
        art = AlbumArt(30)
        self._load_art(p["art"], art)
        inner.pack_start(art, False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        texts.set_valign(Gtk.Align.CENTER)
        texts.pack_start(w.label(p["title"], "title"), False, False, 0)
        texts.pack_start(w.label(p["artist"] or p["app"], "subtitle"), False, False, 0)
        inner.pack_start(texts, True, True, 0)
        jump.add(inner)
        row.pack_start(jump, True, True, 0)
        for icon, method in (("media-skip-backward-symbolic", "Previous"),
                             ("media-playback-pause-symbolic" if p["playing"]
                              else "media-playback-start-symbolic", "PlayPause"),
                             ("media-skip-forward-symbolic", "Next")):
            b = Gtk.Button()
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_valign(Gtk.Align.CENTER)
            w.add_class(b, "icon-btn")
            b.add(w.image((icon,), 14 if method == "PlayPause" else 11))
            b.connect("clicked", self._media_cmd, method, p["bus"])
            row.pack_start(b, False, False, 0)
        return row

    def _media_cmd(self, _btn, method, bus=None):
        self.media.command(bus or self.player_bus, method)
        GLib.timeout_add(300, lambda: (self._refresh_media(), False)[1])

    # ============================================================== refresh
    def refresh(self, parts=None):
        """Pull state from the system (slow parts in a thread).
        parts=None means everything; otherwise a set like {"sound", "bt"}."""
        if not self.visible_now:
            return False
        want = (lambda p: True) if parts is None else (lambda p: p in parts)

        def gather():
            st = {}
            if want("wifi") and be.WiFi.available:
                st["wifi"] = be.WiFi.status()
                st["wifi"]["vpn"] = [v["name"] for v in be.Network.vpns() if v["active"]]
                st["wifi"]["eth"] = any(e["connected"] for e in be.Network.ethernet())
            if want("bt") and be.Bluetooth.available:
                st["bt"] = be.Bluetooth.status()
            if want("air") and be.Airplane.available:
                st["air"] = be.Airplane.enabled()
            if want("sound") and be.Sound.available:
                st["sound"] = be.Sound.get()
            if want("mic") and be.Sound.available:
                st["mic"] = be.Sound.mic_get()
            return st

        if any(want(p) for p in ("wifi", "bt", "air", "sound", "mic")):
            be.in_thread(gather, self._apply_state)
        if parts is None or parts & {"local", "brightness", "battery"}:
            self._update_local()
        if want("media"):
            self._refresh_media()
        return True

    def _on_live(self, parts):
        """System announced a change (see live.py)."""
        self.refresh(parts)
        page = self.stack.get_visible_child_name()
        if page == "sound" and "sound" in parts:
            self._load_outputs()
        elif page == "mic" and "mic" in parts:
            self._load_inputs()
        elif page == "bluetooth" and "bt" in parts:
            if self.bt_scanning:
                # discovery sends a stream of RSSI updates: redraw at most every 1.5 s
                if not self.bt_reload_id:
                    self.bt_reload_id = GLib.timeout_add(1500, lambda: (
                        setattr(self, "bt_reload_id", 0), self._load_bt(quiet=True), False)[2])
            else:
                self._load_bt(quiet=True)
        elif page == "wifi" and "wifi" in parts and not self.wifi_pw_for:
            self._load_wifi(quiet=True)        # VPN / Ethernet / active network

    def _apply_state(self, st):
        if isinstance(st, Exception):
            return
        if "wifi" in st and "wifi" not in self._busy:
            wi = st["wifi"]
            self._last_wifi = wi
            sub = tr("Off") if not wi["enabled"] else (wi["ssid"] or tr("Not connected"))
            if wi.get("eth") and not wi["ssid"]:
                sub = tr("Ethernet")
            if wi.get("vpn"):
                sub += " · VPN"
            self.wifi_row.update(wi["enabled"], sub)
        if "bt" in st and "bt" not in self._busy:
            bt = st["bt"]
            self._last_bt = bt
            sub = tr("Off") if not bt["enabled"] else (
                ", ".join(be.Bluetooth.describe(d) for d in bt["connected"]) or tr("On"))
            self.bt_row.update(bt["enabled"], sub)
        if "air" in st and "air" not in self._busy:
            self.air_row.update(st["air"], tr("On") if st["air"] else tr("Off"))
        if "sound" in st:
            vol, muted = st["sound"]
            self.sound_tile.set_value(min(vol, 100))
            self._update_volume_icon(vol, muted)
        if st.get("mic"):
            vol, muted = st["mic"]
            self.mic_tile.set_value(min(vol, 100))
            self._update_mic_icon(vol, muted)

    def _update_local(self):
        """Cheap state read directly on the main loop (gsettings / D-Bus)."""
        if be.Focus.available:
            on = be.Focus.enabled()
            self.focus_tile.set_active(on, tr("Do Not Disturb") if on else tr("Off"))
        if not self._dark_hold:
            self.dark_tile.set_active(be.Appearance.is_dark())
        self._update_night()
        b = be.Brightness.get()
        if b is not None:
            self.bright_tile.set_value(b)
        k = be.Brightness.keyboard_get()
        w.set_class(self.kbd_tile, "on", bool(k))
        w.set_class(self.caf_tile, "on", self.app.caffeine_on())
        self._update_gray()
        bat = self.battery.get()
        if bat is None:
            self.batt_label.set_text("")
        else:
            pct, charging = bat
            level = "full" if pct > 90 else "good" if pct > 50 else "low" if pct > 20 \
                else "caution"
            name = "battery-%s%s-symbolic" % (level, "-charging" if charging else "")
            self.batt_icon.set_from_icon_name(w.icon_name(name, "battery-good-symbolic"),
                                              Gtk.IconSize.MENU)
            self.batt_label.set_text("%d%%%s" % (pct, tr(" · Charging") if charging else ""))

    def _update_night(self):
        on = be.NightLight.enabled() if be.NightLight.available else False
        self.night_tile.set_active(on)

    def _refresh_media(self):
        shown = self.player_bus

        def fetch():
            found = self.media.players()
            info = self.media.pick(found, shown)
            others = [p for p in found if p is not info]
            return info, (self.media.streams(info["bus"]) if info else []), others

        def done(res):
            info, streams, others = (None, [], []) if isinstance(res, Exception) else res
            if info and self.np_dismissed is not None:
                # hidden with x: back as soon as something (re)starts playing
                key = (info["bus"], info["title"])
                if not info["playing"]:
                    self.np_paused_since = True
                elif self.np_paused_since or key != self.np_dismissed:
                    self.np_dismissed = None
                if self.np_dismissed is not None:
                    self.player_bus = info["bus"]
                    if self.np_tile.get_visible():
                        self._show(self.np_tile, False)
                        self._fit()
                    return
            if not info:
                self.player_bus = None
                if self.np_tile.get_visible():
                    self._show(self.np_tile, False)
                    self._fit()
                return
            self.player_bus = info["bus"]
            self.player_title = info["title"]
            if self._show_others(others):
                self._fit()
            self.np_open.set_tooltip_text(tr("Open %s") % info["app"])
            self.np_title.set_text(info["title"])
            self.np_artist.set_text(info["artist"] or info["app"])
            self.np_play.set_from_icon_name(
                "media-playback-pause-symbolic" if info["playing"]
                else "media-playback-start-symbolic", Gtk.IconSize.MENU)
            self._load_art(info["art"])
            self.np_streams = streams
            self.np_player_vol = info.get("volume") is not None
            self.np_mute.set_sensitive(bool(streams))
            show_vol = bool(streams) or self.np_player_vol
            if show_vol:
                muted = bool(streams) and all(a["muted"] for a in streams)
                vol = (round(info["volume"] * 100) if self.np_player_vol
                       else max(a["volume"] for a in streams))
                if not self.np_scale.has_grab():
                    self.np_lock = True
                    self.np_scale.set_value(min(vol, 100))
                    self.np_lock = False
                self._media_vol_icon(vol, muted)
                self.np_scale.set_opacity(0.45 if muted else 1.0)
            if show_vol != self.np_vol.get_visible():
                self._show(self.np_vol, show_vol)
                self._fit()
            if not self.np_tile.get_visible() and self.module_on("media"):
                self._show(self.np_tile, True)
                self._fit()
        be.in_thread(fetch, done)

    def _load_art(self, url, target=None):
        target = target or self.np_art
        if not url:
            target.set_pixbuf(None)
            return
        if url in self.art_cache:
            target.set_pixbuf(self.art_cache[url])
            return

        def fetch():
            size = AlbumArt.SIZE * 2
            if url.startswith("file://"):
                path = urllib.parse.unquote(urllib.parse.urlparse(url).path)
                return GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size, size, True)
            if url.startswith(("http://", "https://")):
                data = urllib.request.urlopen(url, timeout=4).read(4 * 1024 * 1024)
                loader = GdkPixbuf.PixbufLoader()
                loader.set_size(size, size)
                loader.write(data)
                loader.close()
                return loader.get_pixbuf()
            return None

        def done(pb):
            pb = None if isinstance(pb, Exception) else pb
            if len(self.art_cache) > 20:
                self.art_cache.clear()
            self.art_cache[url] = pb
            target.set_pixbuf(pb)
        be.in_thread(fetch, done)

    # ======================================================== show / hide
    def _geometry(self):
        display = Gdk.Display.get_default()
        seat = display.get_default_seat()
        _s, px, py = seat.get_pointer().get_position()
        mon = display.get_monitor_at_point(px, py) or display.get_primary_monitor()
        return mon.get_geometry(), mon.get_workarea()

    def show_panel(self):
        if self.visible_now:
            return
        lock = getattr(self.app, "lock", None)
        if lock is not None and lock.active:
            return                      # the lock screen owns input
        self.visible_now = True
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack.set_visible_child_name("main")
        self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self.wifi_pw_for = None
        geo, wa = self._geometry()
        self.origin = (wa.x + wa.width - EDGE_GAP - PANEL_WIDTH - MARGIN, wa.y + EDGE_GAP - MARGIN)
        self.screen_at = (geo.x, geo.y, geo.width, geo.height)
        self._beheld = None
        if self.effective_mode() == "liquid" and self.config["appearance"] == "auto":
            self._beheld = wallpaper.screen_light(self.origin[0] + MARGIN, self.origin[1] + MARGIN, PANEL_WIDTH, 480)
        self.apply_style()
        self._frost = [self._frost_for("main")] * 2 + [0]
        self._update_local()
        self.refresh()

        self._limit_height(wa.height)
        width = PANEL_WIDTH + 2 * MARGIN
        x = wa.x + wa.width - EDGE_GAP - PANEL_WIDTH - MARGIN
        y = wa.y + EDGE_GAP - MARGIN
        if frame.look():        # flush with the bar above and the frame beside it
            x, y = wa.x + wa.width - PANEL_WIDTH - MARGIN, wa.y - MARGIN
        self.origin = (x, y)

        framed = frame.look() is not None
        self.set_size_request(width, -1)
        if framed:                  # the window stays put: its content comes down out of the bar
            self.slid_up = 4000     # nothing shows until it starts coming down
            self.move(x, y)
        else:
            self.slid_up = 0
            self.move(x, y if self.effective_mode() == "liquid" else y - 10)
        whole = self._whole()
        self.set_opacity(1.0 if framed else 0.0)
        self.get_child().show_all()
        self._apply_layout()
        self.show()
        if getattr(self, "_snip_on", False):
            self.get_window().raise_()          # above the capture screen
        if framed:
            self._slide(True)
        else:
            # Liquid Glass swells out of the corner instead (Cinnamon does it, window and glass as one)
            if whole:           # what we paint is there from the start: window and glass come as one
                GLib.timeout_add(25, lambda: (self.visible_now and self.set_opacity(1.0), False)[1])
            else:
                self._animate(0.0, 1.0, 170, y if self.effective_mode() == "liquid" else y - 10, y)
        self.live.start()
        self._been, self._out, self._from, self._loose = False, 0, None, False
        if not self.watch_id:
            self.watch_id = GLib.timeout_add(60, self._watch_pointer)
        # events drive updates now; a slow full refresh is only a safety net
        if self.refresh_id:
            GLib.source_remove(self.refresh_id)
        self.refresh_id = GLib.timeout_add(15000, self.refresh)

    def hide_panel(self, then=None):
        if not self.visible_now:
            return
        self.visible_now = False
        if self.watch_id:
            GLib.source_remove(self.watch_id)
            self.watch_id = 0
        self._set_scan(False)
        self.live.stop()
        if self.refresh_id:
            GLib.source_remove(self.refresh_id)
            self.refresh_id = 0
        self._ungrab()
        snip_win = getattr(self, "_snip_win", None)
        if snip_win is not None:
            snip_win.take_back()            # the capture screen needs mouse and keys again
        y = self.origin[1]

        def finished():
            self.hide()
            self.set_opacity(1.0)
            frame.retract("glassdeck")
            if then:
                GLib.timeout_add(60, lambda: (then(), False)[1])
        if frame.look():
            self._slide(False, finished)
        else:
            liquid_now = self.effective_mode() == "liquid"
            if liquid_now:
                self.queue_draw()           # says that it leaves
            if self._whole():
                if self.anim_id:
                    GLib.source_remove(self.anim_id)

                def gone():
                    self.anim_id = 0
                    finished()
                    return False
                self.anim_id = GLib.timeout_add(190, gone)
            else:
                self._animate(1.0, 0.0, 120, y, y if liquid_now else y - 6, finished)

    def _whole(self):
        """Does Cinnamon fade and swell the whole panel, what is painted on the glass included?"""
        return self.effective_mode() == "liquid" and self.glass.version >= 3 and not frame.look()

    def _report_tab(self, *_a):
        if not self.visible_now or not frame.look():
            return
        self._tell_frame()

    def _tell_frame(self):
        """Where the part of the tab below the bar is, for FrameDeck's shadow."""
        scale = self.get_scale_factor()
        x, y = self.origin
        height = self.get_allocated_height() - 2 * MARGIN - self.slid_up
        if height > 1:
            frame.report("glassdeck", (x + MARGIN) * scale, (y + MARGIN) * scale,
                         PANEL_WIDTH * scale, int(height) * scale, "tr")
        else:
            frame.retract("glassdeck")

    def _slide(self, down, done=None):
        """In the screen frame the panel comes down out of the bar and goes back up into it: the
        window stays put and what it draws moves, cut off at the bar's lower edge."""
        if self.anim_id:
            GLib.source_remove(self.anim_id)
        nat = self.get_preferred_size()[1]
        tall = max(self.get_allocated_height(), nat.height) - 2 * MARGIN
        first = self.slid_up if not down else tall
        last = 0 if down else tall
        ms = 200 if down else 140
        start = GLib.get_monotonic_time()

        def step():
            t = min(1.0, (GLib.get_monotonic_time() - start) / (ms * 1000.0))
            e = 1 - (1 - t) ** 3 if down else t ** 3
            self.slid_up = int(round(first + (last - first) * e))
            self.queue_draw()
            self._tell_frame()
            if t >= 1.0:
                self.anim_id = 0
                if done:
                    done()
                return False
            return True
        step()
        self.anim_id = GLib.timeout_add(12, step)

    def _watch_pointer(self):
        """The panel closes a moment after the pointer has left it. In the screen frame also at once when the pointer
        goes where the dashboard or the dock comes out: open, the panel holds the pointer, so nothing else is hovered."""
        if not self.visible_now:
            self.watch_id = 0
            return False
        display = Gdk.Display.get_default()
        pointer = display.get_default_seat().get_pointer()
        if self.stack.get_visible_child_name() in PINNED:
            self._out = 0
            self._hold_again(pointer)
            return True
        _s, x, y = pointer.get_position()
        monitor = display.get_monitor_at_point(x, y) or display.get_primary_monitor()
        geo = monitor.get_geometry()
        mask = Gdk.get_default_root_window().get_device_position(pointer)[3]
        scale = self.get_scale_factor()
        elsewhere = frame.look() and not mask & Gdk.ModifierType.BUTTON1_MASK and not getattr(self, "_snip_on", False) \
            and frame.wanted_elsewhere(x * scale, y * scale, (geo.y + geo.height - 1) * scale)
        if elsewhere or (self.config["close_on_leave"] or self._loose) and self._left(x, y, mask):
            self.watch_id = 0
            self.hide_panel()
            return False
        return True

    def _hold_again(self, pointer):
        """On a page of the settings a press outside closes the panel, which it only sees while it holds the pointer:
        after a shortcut it takes it back, unless what the shortcut opened (a menu, a screenshot) holds it now."""
        self._tick += 1
        if self.seat is not None or self._tick % 10 or self._shooting or getattr(self, "_snip_on", False):
            return
        buttons = Gdk.ModifierType.BUTTON1_MASK | Gdk.ModifierType.BUTTON2_MASK | Gdk.ModifierType.BUTTON3_MASK
        if not Gdk.get_default_root_window().get_device_position(pointer)[3] & buttons and not self._taken():
            self._grab()

    def _left(self, x, y, mask):
        """Has the pointer been on the panel, and is it away from it for a third of a second now?"""
        win = self.get_window()
        if win is None or not win.is_viewable():
            return False
        (ox, oy), alloc, near = win.get_origin()[1:], self.get_allocation(), 14
        gx, gy, gw, _gh = self.screen_at
        # the corner that opens it and the bar above it count as the panel
        if ox + MARGIN - near <= x < gx + gw and gy <= y <= oy + alloc.height - MARGIN + near:
            self._been, self._out = True, 0
            return False
        if self._from is None:
            self._from = (x, y)
        if not self._been:              # opened with a key: the pointer is elsewhere, a click there closes the panel
            if self.seat is not None or max(abs(x - self._from[0]), abs(y - self._from[1])) < 8:
                return False
        buttons = Gdk.ModifierType.BUTTON1_MASK | Gdk.ModifierType.BUTTON2_MASK | Gdk.ModifierType.BUTTON3_MASK
        entry = self.get_focus()
        if mask & buttons or getattr(self, "_snip_on", False) or self._shooting or self._capturing \
                or Gtk.grab_get_current() not in (None, self) or isinstance(entry, Gtk.Entry) and entry.get_text():
            self._out = 0
            return False
        self._out += 1
        return self._out > 5 and (self.seat is not None or not self._taken() or self._out % 6 == 0 and self._cinnamon_holds())

    @staticmethod
    def _cinnamon_holds():
        """Is it a menu or a dialog of Cinnamon's that holds the pointer? Then nobody is drawing."""
        try:
            ok, out = Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
                "org.Cinnamon", "/org/Cinnamon", "org.Cinnamon", "Eval", GLib.Variant("(s)", ("imports.ui.main.modalCount > 0",)),
                None, Gio.DBusCallFlags.NONE, 500, None).unpack()
        except GLib.Error:
            return False
        return bool(ok) and out == "true"

    def _taken(self):
        """Does another program hold the pointer (someone is drawing the area of a screenshot)?"""
        seat = Gdk.Display.get_default().get_default_seat()
        if seat.grab(self.get_window(), Gdk.SeatCapabilities.POINTER, True, None, None, None, None) != Gdk.GrabStatus.SUCCESS:
            return True
        seat.ungrab()
        return False

    def toggle(self):
        if self.visible_now:
            self.hide_panel()
        else:
            self.show_panel()

    def _animate(self, a0, a1, ms, y0, y1, done=None):
        if self.anim_id:
            GLib.source_remove(self.anim_id)
        start = GLib.get_monotonic_time()

        def step():
            t = min(1.0, (GLib.get_monotonic_time() - start) / (ms * 1000.0))
            e = 1 - (1 - t) ** 3          # ease-out cubic
            self.set_opacity(a0 + (a1 - a0) * e)
            self.move(self.origin[0], int(round(y0 + (y1 - y0) * e)))
            if t >= 1.0:
                self.anim_id = 0
                if done:
                    done()
                return False
            return True
        self.anim_id = GLib.timeout_add(12, step)

    # ------------------------------------------------- grabbing / closing
    def _grab(self):
        if not self.visible_now or self.get_window() is None \
                or not self.get_window().is_viewable():
            return False
        self.seat = Gdk.Display.get_default().get_default_seat()
        status = self.seat.grab(self.get_window(), Gdk.SeatCapabilities.ALL, True,
                                None, None, None, None)
        if status != Gdk.GrabStatus.SUCCESS:
            # someone else holds a grab (e.g. a mouse button is down); retry
            self._grab_tries = getattr(self, "_grab_tries", 0) + 1
            if self._grab_tries < 20:
                GLib.timeout_add(100, self._grab)
            else:
                # couldn't get input (another app's menu...): an ungrabbed panel can't
                # close on an outside click, so it does when the pointer leaves it
                self._grab_tries, self._loose = 0, True
            return False
        self._grab_tries, self._loose = 0, False
        # popups never become 'active' on their own; tell GTK we have focus so
        # entries (Wi-Fi password) get a caret and keyboard input.
        try:
            ev = Gdk.Event.new(Gdk.EventType.FOCUS_CHANGE)
            ev.focus_change.window = self.get_window()
            ev.focus_change.send_event = 1
            ev.focus_change.in_ = 1
            self.send_focus_change(ev)
        except Exception:
            pass
        return False

    def _ungrab(self):
        if self.seat is not None:
            self.seat.ungrab()
            self.seat = None

    def _inside(self, xr, yr):
        win = self.get_window()
        if win is None:
            return False
        ox, oy = win.get_origin()[1:]
        alloc = self.get_allocation()
        return (ox + MARGIN <= xr <= ox + alloc.width - MARGIN and
                oy + MARGIN <= yr <= oy + alloc.height - MARGIN)

    def _on_button(self, _w, event):
        if not self._inside(event.x_root, event.y_root):
            self.hide_panel()
            return True
        if self.seat is None:           # let go for a shortcut, and now in use again
            GLib.idle_add(self._grab)
        return False

    @staticmethod
    def _plain(event):
        """Esc, Return or Tab on their own: keys of the panel, not a shortcut."""
        held = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.MOD4_MASK
        return event.keyval in (Gdk.KEY_Escape, Gdk.KEY_Return, Gdk.KEY_Tab) and not event.state & held

    # Everything else Cinnamon has a shortcut for (the Super key and its menu, applets', extensions'...):
    # the panel holds the keyboard, so Cinnamon is asked to run it, once the panel is out of the way.
    FIND_BINDING = ("(function(){const K=imports.ui.main.keybindingManager;"
                    "let id=global.display.get_keybinding_action(%d,%d),own=id>0;"
                    "if(!K.bindings.get(id)){id=0;for(let [i,b] of K.bindings)"
                    "if(b.bindings.some(x=>String(x)===%s)){id=i;break;}}"
                    "let b=K.bindings.get(id);if(!b)return own?-1:0;if(!%s)return id;"
                    "let m=/^media-keys-(\\d+)$/.exec(b.name);"
                    "if(m)K._proxy.HandleKeybindingRemote(parseInt(m[1]));else K.invoke_keybinding_action_by_id(id);"
                    "return id;})()")

    def _ask_cinnamon(self, code, state, name, run):
        try:
            ok, out = Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
                "org.Cinnamon", "/org/Cinnamon", "org.Cinnamon", "Eval",
                GLib.Variant("(s)", (self.FIND_BINDING % (code, state, json.dumps(name), "true" if run else "false"),)),
                None, Gio.DBusCallFlags.NONE, 1500, None).unpack()
        except GLib.Error:
            return 0
        return int(out) if ok and out.lstrip("-").isdigit() else 0

    @staticmethod
    def _press_again(code, state):
        """The same key once more, now that the panel has let go: for what the window manager itself answers to (Alt+F2,
        Alt+Tab, tiling, changing workspace)."""
        try:
            from Xlib import X, XK, display
            from Xlib.ext import xtest
            d = display.Display()
            try:
                down = d.query_keymap()
                held = lambda c: down[c // 8] >> c % 8 & 1
                if held(code):              # its own release is still to come
                    for kind in (X.KeyRelease, X.KeyPress):
                        xtest.fake_input(d, kind, code)
                else:                       # tapped so quickly that it is up already
                    names = ((Gdk.ModifierType.CONTROL_MASK, "Control_L"), (Gdk.ModifierType.MOD1_MASK, "Alt_L"),
                             (Gdk.ModifierType.SHIFT_MASK, "Shift_L"), (Gdk.ModifierType.MOD4_MASK, "Super_L"))
                    now = d.screen().root.query_pointer().mask
                    keys = [d.keysym_to_keycode(XK.string_to_keysym(n)) for m, n in names if state & int(m) and not now & int(m)]
                    for c in keys + [code]:
                        xtest.fake_input(d, X.KeyPress, c)
                    for c in [code] + keys[::-1]:
                        xtest.fake_input(d, X.KeyRelease, c)
                d.sync()
            finally:
                d.close()
        except Exception:
            pass

    def _cinnamon_key(self, event):
        held = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.MOD4_MASK
        function = Gdk.KEY_F1 <= event.keyval <= Gdk.KEY_F35
        if event.is_modifier or not (event.state & held or function):
            return False
        state = int(event.state & (held | Gdk.ModifierType.SHIFT_MASK))
        name = Gtk.accelerator_name(Gdk.keyval_to_lower(event.keyval),
                                    event.state & Gtk.accelerator_get_default_mod_mask())
        code = event.hardware_keycode
        found = self._ask_cinnamon(code, state, name, False)
        if not found:
            return False
        self._let_go(lambda: self._press_again(code, state) if found < 0 else self._ask_cinnamon(code, state, name, True))
        return True

    def _let_go(self, run):
        """Runs a shortcut that needs mouse and keys. The panel stays, so that it can be in a picture: it closes when the
        pointer leaves it (a page of its settings with a press outside)."""
        self._ungrab()
        self._loose, self._tick = True, 0
        GLib.timeout_add(60, lambda: run() and False)

    def _super_released(self, _w, event):
        """The Super key tapped on its own (the menu)."""
        name = {Gdk.KEY_Super_L: "Super_L", Gdk.KEY_Super_R: "Super_R"}.get(event.keyval)
        alone, self._super_alone = self._super_alone, False
        if not name or not alone:
            return False
        code = event.hardware_keycode
        if self._ask_cinnamon(code, 0, name, False) <= 0:
            return False
        self._let_go(lambda: self._ask_cinnamon(code, 0, name, True))
        return True

    def _shot_key(self, event):
        """While the panel is open it holds the keyboard (to close on outside
        clicks and to take Wi-Fi passwords), so Cinnamon never sees Print
        Screen. Match the user's own screenshot shortcuts here and take the
        picture ourselves - with the panel in it, which is usually the point."""
        def norm(mods):
            # X reports Super as Mod4; accelerators say <Super>
            if mods & Gdk.ModifierType.MOD4_MASK:
                mods |= Gdk.ModifierType.SUPER_MASK
            return int(mods & Gtk.accelerator_get_default_mod_mask())
        if self._plain(event):
            return False
        state = norm(event.state)
        keyval = Gdk.keyval_to_lower(event.keyval)
        if keyval == Gdk.KEY_Sys_Req:   # Alt+Print arrives as SysRq
            keyval = Gdk.KEY_Print
        for accel, kind, clip in be.Screenshot.shortcuts():
            key, mods = Gtk.accelerator_parse(accel)
            if key and Gdk.keyval_to_lower(key) == keyval and norm(mods) == state:
                self._shot_from_key(kind, clip)
                return True
        return False

    # ------------------------------------------------ Cinnamon's hot corners
    # The panel holds the pointer, so Cinnamon's own hot corners (the other
    # three corners of the screen) never see it while it is open. Notice the
    # pointer reaching one, close the panel and run what that corner does.
    def _on_motion(self, _w, event):
        idx = self._corner_at(event.x_root, event.y_root)
        if idx == self._corner_idx:
            return False
        self._corner_idx = idx
        if self.stack.get_visible_child_name() in PINNED:
            return False
        if self._corner_timer:
            GLib.source_remove(self._corner_timer)
            self._corner_timer = 0
        if idx >= 0:
            action, delay = self._corner_action(idx)
            if action:
                self._corner_timer = GLib.timeout_add(max(delay, 60), self._corner_fire, action)
        return False

    def _corner_at(self, x, y):
        """0 top-left, 1 top-right, 2 bottom-left, 3 bottom-right, -1 none."""
        mon = Gdk.Display.get_default().get_primary_monitor()
        if mon is None:
            return -1
        g = mon.get_geometry()
        near = 3
        left = x <= g.x + near
        right = x >= g.x + g.width - 1 - near
        top = y <= g.y + near
        bottom = y >= g.y + g.height - 1 - near
        if top and left:
            return 0
        if top and right:
            return 1
        if bottom and left:
            return 2
        if bottom and right:
            return 3
        return -1

    def _corner_action(self, idx):
        if idx == 1 and self.config["trigger"] == "hotcorner":
            return None, 0          # that one opened this panel
        try:
            layout = Gio.Settings.new("org.cinnamon").get_strv("hotcorner-layout")
            parts = layout[idx].split(":")
        except (GLib.Error, IndexError):
            return None, 0
        if len(parts) < 3 or parts[1] != "true":
            return None, 0
        try:
            delay = int(parts[-1])
        except ValueError:
            delay = 0
        return ":".join(parts[:-2]), delay

    def _corner_fire(self, action):
        self._corner_timer = 0
        self._corner_idx = -1
        js = {"expo": "if (!Main.expo.animationInProgress) Main.expo.toggle();",
              "scale": "if (!Main.overview.animationInProgress) Main.overview.toggle();",
              "desktop": "global.workspace_manager.toggle_desktop(global.get_current_time());"}.get(action)

        def run():
            if js:
                try:
                    Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
                        "org.Cinnamon", "/org/Cinnamon", "org.Cinnamon", "Eval",
                        GLib.Variant("(s)", ("(function(){" + js + "})()",)),
                        None, Gio.DBusCallFlags.NONE, 3000, None)
                except GLib.Error:
                    pass
            else:
                try:
                    subprocess.Popen(["/bin/sh", "-c", action], start_new_session=True,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
                except OSError:
                    pass
            return False
        self.hide_panel(then=run)
        return False

    def _custom_key(self, event):
        """The panel holds the keyboard, so the user's own shortcuts (Flameshot,
        scripts...) never reach Cinnamon while it is open: run them from here.
        The panel lets go of the keyboard first (Flameshot's overlay needs it) and
        closes when the pointer leaves it."""
        if self._plain(event):
            return False
        mods = event.state
        if mods & Gdk.ModifierType.MOD4_MASK:
            mods |= Gdk.ModifierType.SUPER_MASK
        state = int(mods & Gtk.accelerator_get_default_mod_mask())
        keyval = Gdk.keyval_to_lower(event.keyval)
        if keyval == Gdk.KEY_Sys_Req:
            keyval = Gdk.KEY_Print
        for accel, cmd in shortcuts.foreign():
            key, m = Gtk.accelerator_parse(accel)
            if not key or Gdk.keyval_to_lower(key) != keyval:
                continue
            if int(m & Gtk.accelerator_get_default_mod_mask()) != state:
                continue
            self._ungrab()
            self._loose, self._tick = True, 0
            try:
                subprocess.Popen(["/bin/sh", "-c", cmd], start_new_session=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            except OSError:
                self._grab()
                return True
            return True
        return False

    def _shot_from_key(self, kind, clip):
        path = None
        if clip:
            path = os.path.join(GLib.get_user_runtime_dir() or GLib.get_tmp_dir(),
                                "glassdeck-shot-%d.png" % os.getpid())
        # these are the system's screenshot keys: they behave as with the panel
        # closed (the editor has its own shortcut)
        self._shooting = True
        if kind == "area":
            self._ungrab()          # the selection needs the mouse

        def done(p):
            self._shooting, self._out = False, 0
            if kind == "area" and self.visible_now:
                self._grab()
            self._shot_done(p, clip)
        be.Screenshot.capture(kind, done, path)

    # Cinnamon's media-key bindings -> action. The panel holds the keyboard, so
    # Cinnamon never sees Fn+F-keys or a volume knob while it is open: handle
    # them here and the sliders move as you press.
    HW_KEYS = {"volume-up": "vol+", "volume-down": "vol-", "volume-mute": "mute",
               "volume-up-quiet": "vol+", "volume-down-quiet": "vol-",
               "mute-quiet": "mute", "mic-mute": "micmute",
               "screen-brightness-up": "bright+", "screen-brightness-down": "bright-",
               "kbd-brightness-up": "kbd+", "kbd-brightness-down": "kbd-",
               "kbd-brightness-toggle": "kbdtoggle"}
    FALLBACK_KEYS = {"XF86AudioRaiseVolume": "vol+", "XF86AudioLowerVolume": "vol-",
                     "XF86AudioMute": "mute", "XF86AudioMicMute": "micmute",
                     "XF86MonBrightnessUp": "bright+", "XF86MonBrightnessDown": "bright-",
                     "XF86KbdBrightnessUp": "kbd+", "XF86KbdBrightnessDown": "kbd-",
                     "XF86KbdLightOnOff": "kbdtoggle"}

    def _hw_key(self, event):
        def norm(mods):
            if mods & Gdk.ModifierType.MOD4_MASK:
                mods |= Gdk.ModifierType.SUPER_MASK
            return int(mods & Gtk.accelerator_get_default_mod_mask())
        keyval, state = Gdk.keyval_to_lower(event.keyval), norm(event.state)
        action = None
        src = Gio.SettingsSchemaSource.get_default()
        schema = "org.cinnamon.desktop.keybindings.media-keys"
        if src is not None and src.lookup(schema, True) is not None:
            settings = Gio.Settings.new(schema)
            keys = settings.props.settings_schema.list_keys()
            for name, act in self.HW_KEYS.items():
                if name not in keys:
                    continue
                for accel in settings.get_strv(name):
                    k, mods = Gtk.accelerator_parse(accel)
                    if k and Gdk.keyval_to_lower(k) == keyval and norm(mods) == state:
                        action = act
        else:
            for accel, act in self.FALLBACK_KEYS.items():
                k, _m = Gtk.accelerator_parse(accel)
                if k == keyval:
                    action = act
        if not action:
            return False
        self._hw_action(action)
        return True

    def _hw_action(self, action):
        step = 5

        def vol():
            if not be.Sound.available:
                return None
            if action == "mute":
                be.Sound.toggle_mute()
                return be.Sound.get()
            return be.Sound.step(step if action == "vol+" else -step)

        def vol_done(res):
            if res and not isinstance(res, Exception):
                self.sound_tile.set_value(min(res[0], 100))
                self._update_volume_icon(*res)

        def bright():
            return be.Brightness.step(action == "bright+")

        def bright_done(res):
            if isinstance(res, int):
                self.bright_tile.set_value(res)

        def mic():
            be.Sound.mic_toggle_mute()
            return be.Sound.mic_get()

        def mic_done(res):
            if res and not isinstance(res, Exception):
                self.mic_tile.set_value(min(res[0], 100))
                self._update_mic_icon(*res)

        def kbd():
            if action == "kbdtoggle":
                cur = be.Brightness.keyboard_get() or 0
                be.Brightness.keyboard_set(0 if cur > 0 else 100)
            else:
                be.Brightness.keyboard_step(action == "kbd+")
            return be.Brightness.keyboard_get()

        def kbd_done(res):
            w.set_class(self.kbd_tile, "on", bool(res))

        if action in ("vol+", "vol-", "mute"):
            be.in_thread(vol, vol_done)
        elif action in ("bright+", "bright-"):
            be.in_thread(bright, bright_done)
        elif action == "micmute":
            be.in_thread(mic, mic_done)
        else:
            be.in_thread(kbd, kbd_done)

    def _on_key(self, _w, event):
        if self._capturing and self.stack.get_visible_child_name() == "shortcuts":
            self._capture_key(event)
            return True
        self._super_alone = event.keyval in (Gdk.KEY_Super_L, Gdk.KEY_Super_R)
        if (self._shot_key(event) or self._hw_key(event) or self._own_key(event)
                or self._custom_key(event) or self._cinnamon_key(event)):
            self._super_alone = False
            return True
        if event.keyval == Gdk.KEY_Escape:
            if self.stack.get_visible_child_name() != "main":
                self.open_page("main")
            else:
                self.hide_panel()
            return True
        return False

    # ============================================================ drawing
    def _page_drawn(self, page, cr):
        at = cr.user_to_device(0, 0)
        self._page_at[page] = (at[0] - self._corner[0], at[1] - self._corner[1])
        return False

    def _frost_for(self, page):
        """How frosted the ground of a page is: all but the first are read, not glanced at. Liquid Glass can be so clear
        that the first one needs some too."""
        return 1.0 if page != "main" else MAIN_FROST if self.effective_mode() == "liquid" else 0.0

    def _set_frost(self):
        to = self._frost_for(self.stack.get_visible_child_name())
        if to != self._frost[1]:
            self._frost = [self._frost_now(), to, GLib.get_monotonic_time()]
            GLib.timeout_add(16, self._frosting)

    def _frosting(self):
        self.queue_draw()
        return self._frost_now() != self._frost[1]

    def _frost_now(self):
        a, b, since = self._frost
        t = min(1.0, (GLib.get_monotonic_time() - since) / 180000.0) if self.visible_now else 1.0
        return b if t >= 1 else a + (b - a) * (1 - (1 - t) ** 3)

    def _inlay(self, x, y):
        """The tiles, as pieces of glass set into the panel's; only inside the part that scrolls. While one page pushes
        the other away they go with it: with where the page was drawn just now, not where it will be."""
        page, room = self.stack.get_visible_child(), self.stack.get_allocation()
        if self.glass.version < 2 or page is None:
            return {}
        left, top = self.stack.translate_coordinates(self, 0, 0) or (x, y)
        at, tiles, moving = self._page_at.get(page), w.tiles_in(page), self.stack.get_transition_running()
        if moving and at is None:       # it has not come in yet: the other one is all there is
            shown = [(a + left, b + top, c, d) for a, b, c, d in self._was[1]] if self._was else []
        else:
            at = at or (left, top)
            shown, off = [(a + at[0], b + at[1], c, d) for a, b, c, d in tiles], at[0] - left
            if moving and off and self._was and self._was[0] is not page:
                back = off - room.width if off > 0 else off + room.width
                shown += [(a + left + back, b + at[1], c, d) for a, b, c, d in self._was[1]]
        if not moving:
            self._was = (page, tiles)
        return {"gleam": 1, "tile_corner": 24, "clip": (left - x - 6, top - y - 6, room.width + 12, room.height + 12),
                "tiles": [(a - x, b - y, c, d) for a, b, c, d in shown if left - c < a < left + room.width]}

    def _drawn(self, _widget, _cr):
        """The pages are drawn: now it is known where their tiles are, and Cinnamon can be told."""
        if self._pane:
            x, y = self._pane["x"], self._pane["y"]
            self.glass.show(self, **self._pane, **self._inlay(x, y))
        return False

    def _draw(self, _widget, cr):
        alloc = self.get_allocation()
        self._pane, self._corner = None, cr.user_to_device(0, 0)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        x, y = MARGIN, MARGIN
        wd, ht = alloc.width - 2 * MARGIN, alloc.height - 2 * MARGIN
        framed = frame.look()
        if framed or self.effective_mode() != "liquid":
            self.glass.hide(self)
        if framed:
            out = ht - min(self.slid_up, ht)        # the tab grows out of the bar, corners and all
            if out > 0:
                frame.draw(cr, framed, x, y, wd, out, MARGIN)
            if self.slid_up:        # and what is drawn after this (the tiles) rides down with its edge
                cr.rectangle(0, MARGIN, alloc.width, max(0, out))
                cr.clip()
                cr.translate(0, -self.slid_up)
            return False
        mode = self.effective_mode()
        pal, mat = style.colors(mode, self.appearance())

        if mode == "liquid":        # the glass is drawn by Cinnamon, under this window: only its shadow is ours
            own = self.config["liquid"]
            shadow = liquid.look(own)["shadow"]
            cr.save()
            rounded_rect(cr, x, y, wd, ht, LIQUID_RADIUS)
            card = cr.copy_path()
            cr.new_path()
            cr.rectangle(0, 0, alloc.width, alloc.height)
            cr.append_path(card)
            cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
            cr.clip()
            for i in range(SHADOW, 0, -2):
                rounded_rect(cr, x - i * 0.6, y - i * 0.35 + 6, wd + i * 1.2, ht + i * 0.9, LIQUID_RADIUS + i * 0.6)
                cr.set_source_rgba(0, 0, 0, 0.03 * (1 - i / SHADOW) ** 1.5 * shadow / 30)
                cr.fill()
            cr.restore()
            frost = self._frost_now()
            if frost:
                clear = liquid.look(own)
                own = {**{k: round(clear[k] + (max(clear[k], v) - clear[k]) * frost) for k, v in style.FROST.items()},
                       **{k: v for k, v in clear.items() if k not in style.FROST}, **liquid.chosen(False)}
                rounded_rect(cr, x, y, wd, ht, LIQUID_RADIUS)
                r, g, b, a = mat["frost"]
                cr.set_source_rgba(r, g, b, a * frost)
                cr.fill()
            self._pane = dict(x=x, y=y, w=wd, h=ht, corner=LIQUID_RADIUS * 1.5, dark=self.appearance() == "dark", mist=own,
                              enter=[round((x + wd) / alloc.width, 3), round(y / alloc.height, 3)], leave=not self.visible_now, whole=self._whole())
            return False
        if mode == "clear":
            return False            # nothing behind the tiles: the desktop shows through
        if self.composited:
            # soft drop shadow
            for i in range(SHADOW, 0, -2):
                a = 0.018 * (1 - i / SHADOW) ** 1.5 * (2.2 if mode == "matte" else 1.2)
                rounded_rect(cr, x - i * 0.6, y - i * 0.35 + 6, wd + i * 1.2, ht + i * 0.9,
                             RADIUS + i * 0.6)
                cr.set_source_rgba(0, 0, 0, a)
                cr.fill()

        cr.save()
        rounded_rect(cr, x, y, wd, ht, RADIUS)
        cr.clip()
        cr.set_source_rgba(*mat["tint"])
        cr.paint()
        if "frost" in mat:
            red, green, blue, a = mat["frost"]
            cr.set_source_rgba(red, green, blue, a * self._frost_now())
            cr.paint()
        if mode == "glass":
            # glossy light falloff from the top, like macOS materials
            grad = cairo.LinearGradient(0, y, 0, y + ht)
            grad.add_color_stop_rgba(0, 1, 1, 1, 0.07)
            grad.add_color_stop_rgba(0.35, 1, 1, 1, 0.0)
            cr.set_source(grad)
            cr.paint()
        cr.restore()

        if mode == "glass":
            # a rim: light catches the top-left and bottom-right edges, faintly on the dark one
            dark = self.appearance() == "dark"
            hi, lo = (0.34, 0.10) if dark else (0.95, 0.30)
            rounded_rect(cr, x + 0.75, y + 0.75, wd - 1.5, ht - 1.5, RADIUS - 0.75)
            rim = cairo.LinearGradient(x, y, x + wd, y + ht)
            rim.add_color_stop_rgba(0.0, 1, 1, 1, hi)
            rim.add_color_stop_rgba(0.28, 1, 1, 1, lo)
            rim.add_color_stop_rgba(0.72, 1, 1, 1, lo)
            rim.add_color_stop_rgba(1.0, 1, 1, 1, hi * 0.75)
            cr.set_source(rim)
            cr.set_line_width(1.5)
            cr.stroke()
            # soft inner glow just inside the rim
            rounded_rect(cr, x + 2.5, y + 2.5, wd - 5, ht - 5, RADIUS - 2.5)
            cr.set_source_rgba(1, 1, 1, 0.07)
            cr.set_line_width(2.5)
            cr.stroke()
            rounded_rect(cr, x - 0.5, y - 0.5, wd + 1, ht + 1, RADIUS + 0.5)
            cr.set_source_rgba(0, 0, 0, 0.18 if dark else 0.08)
            cr.set_line_width(1)
            cr.stroke()
            return False

        # hairline borders: dark outside, light inside
        rounded_rect(cr, x - 0.5, y - 0.5, wd + 1, ht + 1, RADIUS + 0.5)
        cr.set_source_rgba(0, 0, 0, 0.35 if self.appearance() == "dark" else 0.12)
        cr.set_line_width(1)
        cr.stroke()
        rounded_rect(cr, x + 0.5, y + 0.5, wd - 1, ht - 1, RADIUS - 0.5)
        cr.set_source_rgba(*mat["border"])
        cr.stroke()
        return False
