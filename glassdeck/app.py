"""GlassDeck application: single instance, hot corner, tray icon, CLI."""
import ctypes
import math
import os
import sys

import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from .i18n import tr
from . import __version__
from .config import EXPERIMENTAL, Config, MODES, TRIGGERS
from . import backends as be
from .backends import ColorFilter, ScreenLock, Updates, X11Windows, in_thread, spawn
from .bridge import Bridge, sync_user_extension, USER_EXT_DIR
from .panel import Panel

APP_ID = "io.github.glassdeck.GlassDeck"
AUTOSTART = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
                         "autostart", "glassdeck.desktop")
SYSTEM_AUTOSTART = "/etc/xdg/autostart/glassdeck.desktop"
POLL_MS = 50


class DwellIndicator(Gtk.Window):
    """Tiny progress ring in the corner while the pointer is resting there."""
    SIZE = 30

    def __init__(self, accent):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_app_paintable(True)
        self.get_style_context().add_class("glassdeck-indicator")
        visual = self.get_screen().get_rgba_visual()
        self.ok = visual is not None and self.get_screen().is_composited()
        if visual is not None:
            self.set_visual(visual)
        self.set_size_request(self.SIZE, self.SIZE)
        self.progress = 0.0
        self.accent = accent
        self.connect("draw", self._draw)
        self.connect("realize", self._passthrough)

    def _passthrough(self, *_):
        # let clicks go to whatever is underneath
        self.input_shape_combine_region(cairo.Region())

    def set_progress(self, p, x, y):
        self.progress = p
        self.move(x - self.SIZE - 4, y + 4)
        if not self.get_visible():
            self.show()
        self.queue_draw()

    def _draw(self, _w, cr):
        s = self.SIZE
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        c = s / 2
        cr.arc(c, c, c - 2, 0, 2 * math.pi)
        cr.set_source_rgba(0.1, 0.1, 0.12, 0.55)
        cr.fill()
        rgba = Gdk.RGBA()
        rgba.parse(self.accent)
        cr.set_line_width(3)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.arc(c, c, c - 6, -math.pi / 2, -math.pi / 2 + 2 * math.pi * self.progress)
        cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, 0.95)
        cr.stroke()
        return False


class HotCorner:
    """Watches the global pointer position (X11) and fires on the top-right corner.

    Polling is adaptive so the idle cost stays tiny: rarely while the pointer
    is far from the corner, often once it gets close (a pointer cannot jump
    to the corner faster than the far interval without passing the near zone
    on most moves, and the far interval is short enough to feel instant)."""

    # (distance from the corner in px, poll interval in ms) – first match wins
    STEPS = ((80, 40), (400, 80), (1000, 140))
    FAR_MS = 200            # farther than the last step
    PANEL_OPEN_MS = 400     # nothing to detect while the panel is showing
    OFF_MS = 1000           # trigger disabled: just watch for config changes

    def __init__(self, app):
        self.app = app
        self.since = None          # monotonic µs when the pointer entered the corner
        self.armed = True          # must leave the corner before firing again
        self.indicator = None
        self.polls = 0             # for diagnostics / tests
        GLib.timeout_add(POLL_MS, self._tick)

    def _corner(self):
        """-> (corner_xy or None, distance_to_corner_px, monitor_geometry)"""
        display = Gdk.Display.get_default()
        _s, x, y = display.get_default_seat().get_pointer().get_position()
        mon = display.get_monitor_at_point(x, y)
        if mon is None:
            return None, 10 ** 6, None
        g = mon.get_geometry()
        right, top = g.x + g.width - 1, g.y
        dist = max(right - x, y - top)
        size = self.app.config["corner_size"]
        if dist <= size - 1:
            return (g.x + g.width, g.y), 0, g
        return None, dist, g

    @staticmethod
    def _button_down():
        root = Gdk.get_default_root_window()
        seat = Gdk.Display.get_default().get_default_seat()
        mask = root.get_device_position(seat.get_pointer())[3]
        return bool(mask & (Gdk.ModifierType.BUTTON1_MASK | Gdk.ModifierType.BUTTON3_MASK))

    def _interval(self, dist):
        for limit, ms in self.STEPS:
            if dist <= limit:
                return ms
        return self.FAR_MS

    def _tick(self):
        delay = self._poll()
        GLib.timeout_add(delay, self._tick)
        return False

    def _hide_indicator(self):
        if self.indicator is not None and self.indicator.get_visible():
            self.indicator.hide()

    def _poll(self):
        """One check; returns the delay (ms) until the next one."""
        self.polls += 1
        cfg = self.app.config
        trigger = cfg["trigger"]
        panel = self.app.panel
        if trigger == "off" or self.app.lock.active:
            self.armed, self.since = True, None
            self._hide_indicator()
            return self.OFF_MS
        if panel is not None and getattr(panel, "_snip_on", False) and self._button_down():
            # an area is being dragged or a shape drawn: don't pop up under it
            self.armed, self.since = False, None
            self._hide_indicator()
            return self.PANEL_OPEN_MS
        if panel is not None and panel.visible_now:
            self.since = None
            self._hide_indicator()
            return self.PANEL_OPEN_MS
        corner, dist, geo = self._corner()
        if corner is None or panel is None:
            self.armed = True
            self.since = None
            self._hide_indicator()
            return self._interval(dist)
        if not self.armed:
            return self.STEPS[0][1]
        if self.since is None and cfg["ignore_fullscreen"] and geo is not None and \
                X11Windows.fullscreen_in(geo.x, geo.y, geo.width, geo.height):
            self.armed = False          # wait until the pointer leaves the corner
            return self.STEPS[0][1]
        now = GLib.get_monotonic_time()
        if self.since is None:
            self.since = now
        held = (now - self.since) / 1e6
        need = 0.0 if trigger == "hotcorner" else cfg["dwell_seconds"]
        if held >= need:
            self.armed = False
            self.since = None
            self._hide_indicator()
            panel.show_panel()
        elif trigger == "dwell" and cfg["show_dwell_indicator"] and held > 0.25:
            if self.indicator is None:
                self.indicator = DwellIndicator(cfg["accent"])
            if self.indicator.ok:
                self.indicator.accent = cfg["accent"]
                self.indicator.set_progress((held - 0.25) / max(0.01, need - 0.25), *corner)
        return self.STEPS[0][1]


class GlassDeckApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.config = Config()
        self.panel = None
        self.lock = None
        self.hot = None
        self.tray = None
        self.inhibit_cookie = 0
        self._daemon = False
        opts = [
            ("toggle", "t", "Show or hide the panel"),
            ("show", "s", "Show the panel"),
            ("hide", 0, "Hide the panel"),
            ("grayscale", "g", "Turn the colour filter (Grayscale unless you chose another) on or off"),
            ("settings", 0, "Open GlassDeck settings"),
            ("quit", "q", "Quit the running GlassDeck"),
            ("version", "v", "Print version"),
            ("extension", 0, "Show the browser extension folder and connected browsers"),
        ]
        for name, short, desc in opts:
            self.add_main_option(name, ord(short) if short else 0, GLib.OptionFlags.NONE,
                                 GLib.OptionArg.NONE, desc, None)
        self.add_main_option("mode", ord("m"), GLib.OptionFlags.NONE, GLib.OptionArg.STRING,
                             "Material: matte, liquid, glass or clear (experimental)", "MODE")
        self.add_main_option("page", ord("p"), GLib.OptionFlags.NONE, GLib.OptionArg.STRING,
                             "Open a page: wifi | bluetooth | sound | mic | settings | edit | shot | filters | display | shortcuts", "PAGE")
        self.add_main_option("crt", 0, GLib.OptionFlags.NONE, GLib.OptionArg.STRING,
                             "Turn the CRT filter on as: " + " | ".join(c[0] for c in be.ColorFilter.CRTS), "KIND")
        self.add_main_option("filter", 0, GLib.OptionFlags.NONE, GLib.OptionArg.STRING,
                             "Turn a colour filter on or off: grayscale | deutan | protan | tritan | crt", "NAME")
        self.add_main_option("snip", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             "Screenshot with editor: select an area, draw on it, copy / save / pin", None)
        self.add_main_option("do", 0, GLib.OptionFlags.NONE, GLib.OptionArg.STRING,
                             "Switch something on or off: dark | night | focus | awake", "ACTION")
        self.add_main_option("trigger", 0, GLib.OptionFlags.NONE, GLib.OptionArg.STRING,
                             "Corner trigger: hotcorner (instant) | dwell | off", "TRIGGER")

    # ------------------------------------------------------------ lifecycle
    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()                       # keep running in the background
        # Browser tab switching is shelved: only with GLASSDECK_EXPERIMENTAL=1
        self.ext_dir = sync_user_extension() if EXPERIMENTAL else None
        self.bridge = Bridge() if EXPERIMENTAL else None
        if self.bridge is not None:
            self.bridge.start()
        self.panel = Panel(self)
        self.panel.media.bridge = self.bridge
        self.lock = ScreenLock(self._lock_changed)
        self.hot = HotCorner(self)
        self._sync_tray()
        self.config.connect(self._config_changed)
        self._watch_for_upgrade()
        self._watch_for_updates()
        ColorFilter.sync_extension()

    # ------------------------------------------------------- update check
    def _watch_for_updates(self):
        """A .deb installed by hand gets no updates from the Update Manager,
        so look for a newer release ourselves: shortly after login, then
        hourly (Updates.check only really asks GitHub once a day)."""
        self.update_info = Updates.cached(__version__)  # known from an earlier check
        self.update_error = False
        self.update_installing = False
        self._update_busy = False
        self.panel.sync_update()
        GLib.timeout_add_seconds(90, lambda: (self.check_updates(), False)[1])
        GLib.timeout_add_seconds(3600, lambda: (self.check_updates(), True)[1])

    def check_updates(self, force=False):
        """force=True: the Check Now button (asks GitHub right away, no
        notification - the answer is shown in Settings)."""
        if self._update_busy or not (force or self.config["check_updates"]):
            return
        self._update_busy = True
        self.update_error = False

        def work():
            return Updates.check(__version__, force=force)

        def got(res):
            self._update_busy = False
            if isinstance(res, Exception):
                self.update_error = True
            else:
                self.update_info = res
            self.panel.sync_update()
        in_thread(work, got)

    def start_update(self):
        """The update bar / Update Now: download the new .deb and install it
        (Mint asks for the password). The upgrade watcher then restarts us."""
        info = self.update_info
        if not info or self.update_installing:
            return
        self.update_installing = True
        self.panel.hide_panel()     # the password dialog needs the keyboard
        self.panel.sync_update()
        notify = lambda title, body: spawn(["notify-send", "-a", "GlassDeck", "-i", "glassdeck",
                                            title, body])
        notify(tr("Updating GlassDeck"), tr("Downloading %s…") % info["version"])

        def done(res):
            self.update_installing = False
            ok, msg = (False, tr("Update failed.")) if isinstance(res, Exception) else res
            if ok:
                self.update_info = None
                notify(tr("GlassDeck updated"), msg + tr(" Restarting…"))
                self._check_upgrade()       # restart into the new version now
            else:
                notify(tr("GlassDeck update"), msg)
            self.panel.sync_update()
        in_thread(Updates.install, done, info, __version__)

    # ------------------------------------------------------- self-upgrade
    def _watch_for_upgrade(self):
        """An apt upgrade replaces the files but leaves this process running the
        old code. Every 30 s, check whether our own version file changed and
        restart into the new version (one stat() call: costs nothing)."""
        self._upgrade_id = 0
        self._init_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       "__init__.py")
        self._init_mtime = self._mtime()
        GLib.timeout_add_seconds(30, self._check_upgrade)

    def _mtime(self):
        try:
            return os.stat(self._init_path).st_mtime_ns
        except OSError:
            return None

    def _check_upgrade(self):
        m = self._mtime()
        if m is not None and m != self._init_mtime and not self._upgrade_id:
            self._init_mtime = m
            # dpkg may still be writing other files: give it a few seconds
            self._upgrade_id = GLib.timeout_add(3000, self._maybe_restart)
        return True

    @staticmethod
    def _installed_version():
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "__init__.py")
        try:
            with open(path) as f:
                for line in f:
                    if line.startswith("__version__"):
                        return line.split("=", 1)[1].strip().strip("\"'")
        except OSError:
            pass
        return None

    def restart(self):
        """Start GlassDeck again in this same process (used after a language change)."""
        launcher = os.path.abspath(sys.argv[0])
        try:
            self.config.save()
            sys.stdout.flush()
            sys.stderr.flush()
            os.execv(sys.executable, [sys.executable, launcher, "--page", "settings"])
        except OSError:
            pass
        return False

    def _maybe_restart(self):
        self._upgrade_id = 0
        new = self._installed_version()
        if not new or new == __version__:
            return False
        if self.panel is not None and self.panel.visible_now:
            # don't yank the panel away while it's in use; try again later
            self._upgrade_id = GLib.timeout_add(5000, self._maybe_restart)
            return False
        launcher = os.path.abspath(sys.argv[0])
        try:
            sys.stdout.flush()
            sys.stderr.flush()
            os.execv(sys.executable, [sys.executable, launcher])
        except OSError:
            pass
        return False

    def _lock_changed(self, active):
        # the lock screen takes over input: never leave the panel open under it
        if active and self.panel is not None:
            self.panel.hide_panel()

    def do_shutdown(self):
        if self._daemon:
            from . import frame
            frame.retract("glassdeck")
        Gtk.Application.do_shutdown(self)

    def do_command_line(self, cmdline):
        opts = cmdline.get_options_dict().end().unpack()
        if opts.get("version"):
            cmdline.print_literal("GlassDeck %s\n" % __version__)
            return 0
        if opts.get("extension") and self.bridge is None:
            cmdline.print_literal("Browser tab switching is disabled "
                                  "(start with GLASSDECK_EXPERIMENTAL=1).\n")
            return 0
        if opts.get("extension"):
            cmdline.print_literal(
                "Extension folder: %s\nConnected browsers: %s\n"
                % (self.ext_dir or "(not shipped)",
                   ", ".join(self.bridge.connected_browsers()) or "none"))
            return 0
        if opts.get("quit"):
            self.quit()
            return 0
        if "mode" in opts:
            mode = "matte" if opts["mode"] == "mate" else opts["mode"]
            if mode not in MODES:
                cmdline.printerr_literal("Unknown mode %r (use %s)\n" % (mode, ", ".join(MODES)))
                return 2
            self.config.set("mode", mode)
        if "trigger" in opts:
            if opts["trigger"] not in TRIGGERS:
                cmdline.printerr_literal("Unknown trigger %r\n" % opts["trigger"])
                return 2
            self.config.set("trigger", opts["trigger"])
        if opts.get("grayscale"):
            self.panel._toggle_gray()
        if "filter" in opts:
            if opts["filter"] not in [m[0] for m in be.ColorFilter.MODES]:
                cmdline.printerr_literal("Unknown filter %r\n" % opts["filter"])
                return 2
            self.panel.toggle_filter(opts["filter"])
        if "crt" in opts:
            if opts["crt"] not in [c[0] for c in be.ColorFilter.CRTS]:
                cmdline.printerr_literal("Unknown CRT %r\n" % opts["crt"])
                return 2
            self.panel._crt_pick(opts["crt"])
        if "do" in opts:
            if opts["do"] not in ("dark", "night", "focus", "awake"):
                cmdline.printerr_literal("Unknown action %r\n" % opts["do"])
                return 2
            self.panel.do_action(opts["do"])
        if opts.get("snip"):
            self.panel.snip(keep_panel=True)        # with the panel in the picture, if it is open
        elif opts.get("toggle"):
            self.panel.toggle()
        elif opts.get("show"):
            self.panel.show_panel()
        elif opts.get("hide"):
            self.panel.hide_panel()
        elif opts.get("settings") or opts.get("page"):
            page = "settings" if opts.get("settings") else opts["page"]
            if page not in ("main", "wifi", "bluetooth", "sound", "mic", "settings", "edit", "shot", "filters", "display", "shortcuts"):
                cmdline.printerr_literal("Unknown page %r\n" % page)
                return 2
            self.panel.show_panel()
            self.panel.open_page(page)
        return 0

    def _config_changed(self, key, _value):
        if key == "show_tray_icon":
            self._sync_tray()

    # ----------------------------------------------------------------- tray
    def _sync_tray(self):
        want = self.config["show_tray_icon"]
        if want and self.tray is None:
            try:
                gi.require_version("XApp", "1.0")
                from gi.repository import XApp
            except (ImportError, ValueError):
                return
            self.tray = XApp.StatusIcon()
            self.tray.set_name("glassdeck")
            theme = Gtk.IconTheme.get_default()
            icon = next((n for n in ("glassdeck-symbolic", "glassdeck",
                                     "preferences-system-symbolic")
                         if theme.has_icon(n)), "preferences-system")
            self.tray.set_icon_name(icon)
            self.tray.set_tooltip_text(tr("GlassDeck – Control Center"))
            self.tray.connect("activate", lambda *a: self.panel.toggle())
            menu = Gtk.Menu()
            for text, cb in ((tr("Open GlassDeck"), lambda *a: self.panel.show_panel()),
                             (tr("Settings…"), lambda *a: (self.panel.show_panel(),
                                                       self.panel.open_page("settings"))),
                             (tr("Quit"), lambda *a: self.quit())):
                item = Gtk.MenuItem(label=text)
                item.connect("activate", cb)
                menu.append(item)
            menu.show_all()
            self.tray.set_secondary_menu(menu)
            self.tray.set_visible(True)
        elif self.tray is not None:
            self.tray.set_visible(want)

    # ------------------------------------------------------------- caffeine
    def caffeine_on(self):
        return self.inhibit_cookie != 0

    def toggle_caffeine(self):
        if self.inhibit_cookie:
            self.uninhibit(self.inhibit_cookie)
            self.inhibit_cookie = 0
        else:
            self.inhibit_cookie = self.inhibit(
                None, Gtk.ApplicationInhibitFlags.IDLE | Gtk.ApplicationInhibitFlags.SUSPEND,
                "GlassDeck: Keep Awake")
        return self.caffeine_on()

    # ------------------------------------------------------------ autostart
    @staticmethod
    def launcher():
        for cand in (os.path.expanduser("~/.local/bin/glassdeck"), "/usr/bin/glassdeck"):
            if os.path.exists(cand):
                return cand
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return "%s %s" % (sys.executable, os.path.join(root, "bin", "glassdeck"))

    @staticmethod
    def _desktop_hidden(path):
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            return None                      # file does not exist
        return "Hidden=true" in text or "X-GNOME-Autostart-enabled=false" in text

    @classmethod
    def autostart_enabled(cls):
        user = cls._desktop_hidden(AUTOSTART)
        if user is not None:                 # the per-user file wins
            return not user
        return cls._desktop_hidden(SYSTEM_AUTOSTART) is False

    def set_autostart(self, on):
        os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
        if not on and not os.path.exists(SYSTEM_AUTOSTART):
            if os.path.exists(AUTOSTART):
                os.remove(AUTOSTART)
            return
        # the .deb ships /etc/xdg/autostart/glassdeck.desktop: override it per user
        with open(AUTOSTART, "w", encoding="utf-8") as fh:
            fh.write("[Desktop Entry]\nType=Application\nName=GlassDeck\n"
                     "Comment=macOS-style Control Center\n"
                     "Exec=%s\nIcon=glassdeck\nX-GNOME-Autostart-Delay=3\n"
                     "X-GNOME-Autostart-enabled=%s\nHidden=%s\n"
                     % (self.launcher(), "true" if on else "false",
                        "false" if on else "true"))


def main(argv=None):
    # big picture buffers come from mmap and go back to the system when freed; left to itself glibc raises
    # this limit after the first screenshot and keeps the next ones in the heap for good
    try:
        ctypes.CDLL(None).mallopt(-3, 1 << 20)     # M_MMAP_THRESHOLD
    except (OSError, AttributeError):
        pass
    app = GlassDeckApp()
    return app.run(argv if argv is not None else sys.argv)
