"""Event-driven updates while the panel is open.

Instead of re-reading everything every 2 s, GlassDeck listens to what the
system announces and refreshes only the part that changed:

  sound / microphone  `pactl subscribe`               (only while open)
  Wi-Fi / network     `nmcli monitor`                 (only while open)
  airplane mode       `rfkill event`                  (only while open)
  Bluetooth           BlueZ PropertiesChanged/Interfaces*  (system D-Bus)
  brightness          Cinnamon power "Changed" signals     (session D-Bus)
  Now Playing         MPRIS PropertiesChanged + players appearing/leaving
  battery             UPower DisplayDevice PropertiesChanged
  Focus / Dark / Night Light   gsettings "changed"

D-Bus subscriptions stay registered (they cost nothing while idle) but are
ignored when the panel is closed; the helper processes run only while open.
Events are coalesced for 120 ms so a burst becomes one refresh.
"""
import os
import signal
import subprocess

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

from . import backends as be

COALESCE_MS = 120


class _LineWatcher:
    """Run a command and call on_line(text) for each stdout line."""

    def __init__(self, args, on_line):
        self.args = args
        self.on_line = on_line
        self.proc = None
        self.watch = 0
        self.buf = b""

    def start(self):
        if self.proc is not None or not be.have(self.args[0]):
            return
        try:
            self.proc = subprocess.Popen(
                self.args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, env=dict(os.environ, LC_ALL="C"))
        except OSError:
            self.proc = None
            return
        os.set_blocking(self.proc.stdout.fileno(), False)
        self.watch = GLib.io_add_watch(self.proc.stdout.fileno(), GLib.PRIORITY_DEFAULT,
                                       GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._read)

    def _read(self, fd, cond):
        try:
            chunk = os.read(fd, 65536)
        except BlockingIOError:
            return True
        except OSError:
            chunk = b""
        if not chunk:
            self.watch = 0
            self.stop()
            return False
        self.buf += chunk
        *lines, self.buf = self.buf.split(b"\n")
        for line in lines:
            self.on_line(line.decode("utf-8", "replace"))
        return True

    def stop(self):
        if self.watch:
            GLib.source_remove(self.watch)
            self.watch = 0
        if self.proc is not None:
            try:
                self.proc.send_signal(signal.SIGTERM)
                self.proc.wait(timeout=1)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    self.proc.kill()
                except OSError:
                    pass
            try:
                self.proc.stdout.close()
            except OSError:
                pass
            self.proc = None
        self.buf = b""


class LiveUpdates:
    def __init__(self, on_change):
        """on_change(set_of_parts) is called on the main loop, coalesced."""
        self.on_change = on_change
        self.active = False
        self.pending = set()
        self.flush_id = 0

        self.watchers = [
            _LineWatcher(["pactl", "subscribe"], self._pactl_line),
            _LineWatcher(["nmcli", "monitor"], lambda l: self.emit("wifi")),
            _LineWatcher(["rfkill", "event"], lambda l: self.emit("air", "wifi", "bt")),
        ]
        self._subscribe_dbus()
        self._subscribe_gsettings()

    # --------------------------------------------------------------- control
    def start(self):
        self.active = True
        for wt in self.watchers:
            wt.start()

    def stop(self):
        self.active = False
        for wt in self.watchers:
            wt.stop()
        self.pending.clear()

    def emit(self, *parts):
        if not self.active:
            return
        self.pending.update(parts)
        if not self.flush_id:
            self.flush_id = GLib.timeout_add(COALESCE_MS, self._flush)

    def _flush(self):
        self.flush_id = 0
        parts, self.pending = self.pending, set()
        if self.active and parts:
            self.on_change(parts)
        return False

    # --------------------------------------------------------------- sources
    def _pactl_line(self, line):
        # Event 'change' on sink #48 / source #12 / server
        if " on sink" in line or " on server" in line:
            self.emit("sound")
        if " on sink-input" in line:
            self.emit("media")      # Now Playing's volume slider
        if " on source" in line or " on server" in line:
            self.emit("mic")
        if " on card" in line:
            self.emit("sound", "mic")

    def _subscribe_dbus(self):
        try:
            system = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            system = None
        try:
            session = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            session = None
        self._subs = []

        def sub(bus, sender, iface, member, path, arg0, parts, path_ns=False):
            if bus is None:
                return
            flags = (Gio.DBusSignalFlags.MATCH_ARG0_NAMESPACE if arg0 and arg0.endswith(".")
                     else Gio.DBusSignalFlags.NONE)
            if arg0 and arg0.endswith("."):
                arg0 = arg0[:-1]
            sid = bus.signal_subscribe(
                sender, iface, member, None if path_ns else path, arg0, flags,
                lambda *a: self.emit(*parts))
            self._subs.append((bus, sid))

        # BlueZ: adapter power, device connect/disconnect, battery level
        sub(system, "org.bluez", "org.freedesktop.DBus.Properties", "PropertiesChanged",
            None, None, ("bt",), path_ns=True)
        sub(system, "org.bluez", "org.freedesktop.DBus.ObjectManager", None,
            None, None, ("bt",), path_ns=True)
        # UPower laptop battery
        sub(system, "org.freedesktop.UPower", "org.freedesktop.DBus.Properties",
            "PropertiesChanged", "/org/freedesktop/UPower/devices/DisplayDevice", None,
            ("battery",))
        # Cinnamon brightness (screen + keyboard)
        sub(session, "org.cinnamon.SettingsDaemon.Power", None, "Changed",
            "/org/cinnamon/SettingsDaemon/Power", None, ("brightness",))
        # MPRIS: track / play state changes and players appearing or leaving
        sub(session, None, "org.freedesktop.DBus.Properties", "PropertiesChanged",
            "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player", ("media",))
        sub(session, "org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
            "/org/freedesktop/DBus", "org.mpris.MediaPlayer2.", ("media",))

    def _subscribe_gsettings(self):
        for gs, part in ((be.Focus._gs, "local"), (be.NightLight._enabled, "local"),
                         (be.Appearance._scheme, "local"), (be.Appearance._gtk, "local")):
            if gs.available:
                gs.settings.connect("changed::" + gs.key, lambda *a, p=part: self.emit(p))
