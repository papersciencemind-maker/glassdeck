"""System integrations for Linux Mint / Cinnamon.

Everything that touches the system lives here.  Slow calls run in worker
threads and report back on the GTK main loop, so the panel never freezes.
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

from .config import CONFIG_PATH
from .i18n import tr
from .bridge import BUS_TO_BROWSERS


def have(cmd):
    return shutil.which(cmd) is not None


def run(args, timeout=6, input_text=None):
    """Run a command synchronously; returns (returncode, stdout)."""
    try:
        p = subprocess.run(args, capture_output=True, text=True,
                           timeout=timeout, input=input_text,
                           env=dict(os.environ, LC_ALL="C"))
        return p.returncode, p.stdout
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def in_thread(func, callback=None, *args):
    """Run func(*args) in a thread, deliver result to callback on main loop."""
    def worker():
        try:
            result = func(*args)
        except Exception as exc:  # never kill the UI because of a backend
            result = exc
        if callback is not None:
            GLib.idle_add(lambda: (callback(result), False)[1])
    threading.Thread(target=worker, daemon=True).start()


def spawn(args):
    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False


def _split_terse(line):
    """Split an `nmcli -t` line on unescaped ':' and unescape fields."""
    parts = re.split(r"(?<!\\):", line)
    return [p.replace("\\:", ":").replace("\\\\", "\\") for p in parts]


# --------------------------------------------------------------- gsettings
def _settings(schema):
    src = Gio.SettingsSchemaSource.get_default()
    if src is None or src.lookup(schema, True) is None:
        return None
    return Gio.Settings.new(schema)


class GSetting:
    def __init__(self, schema, key):
        self.settings = _settings(schema)
        self.key = key
        if self.settings is not None and \
                self.key not in self.settings.props.settings_schema.list_keys():
            self.settings = None

    @property
    def available(self):
        return self.settings is not None

    def get(self):
        return self.settings.get_value(self.key).unpack() if self.settings else None

    def set_bool(self, value):
        if self.settings:
            self.settings.set_boolean(self.key, value)

    def set_string(self, value):
        if self.settings:
            self.settings.set_string(self.key, value)

    def set_strv(self, value):
        if self.settings:
            self.settings.set_strv(self.key, value)


# ------------------------------------------------------------------- Wi-Fi
class WiFi:
    available = have("nmcli")

    @staticmethod
    def enabled():
        rc, out = run(["nmcli", "-t", "-f", "WIFI", "radio"])
        return rc == 0 and out.strip() == "enabled"

    @staticmethod
    def set_enabled(on):
        run(["nmcli", "radio", "wifi", "on" if on else "off"])

    @staticmethod
    def status():
        """-> dict(enabled, ssid, signal)"""
        info = {"enabled": WiFi.enabled(), "ssid": None, "signal": 0}
        if info["enabled"]:
            rc, out = run(["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL",
                           "dev", "wifi", "list", "--rescan", "no"])
            for line in out.splitlines():
                f = _split_terse(line)
                if len(f) >= 3 and f[0] == "yes":
                    info["ssid"] = f[1] or None
                    info["signal"] = int(f[2] or 0)
                    break
        return info

    @staticmethod
    def networks(rescan=True):
        """rescan=False: what NetworkManager already knows, instantly ("auto"
        would block ~4 s rescanning whenever the last scan is 30 s old)."""
        rc, out = run(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY",
                       "dev", "wifi", "list", "--rescan",
                       "yes" if rescan else "no"], timeout=15)
        known = set(WiFi.known())
        best = {}
        for line in out.splitlines():
            f = _split_terse(line)
            if len(f) < 4 or not f[1]:
                continue
            ssid = f[1]
            net = {"ssid": ssid, "active": f[0] == "*",
                   "signal": int(f[2] or 0),
                   "secure": f[3] not in ("", "--"),
                   "known": ssid in known}
            old = best.get(ssid)
            if old is None or net["active"] or \
                    (not old["active"] and net["signal"] > old["signal"]):
                best[ssid] = net
        return sorted(best.values(),
                      key=lambda n: (not n["active"], not n["known"], -n["signal"]))

    @staticmethod
    def known():
        """-> {ssid: connection uuid} of saved Wi-Fi profiles.
        Profile names often differ from the SSID (Mint names them "Auto <ssid>")."""
        rc, out = run(["nmcli", "-t", "-f", "UUID,TYPE", "connection", "show"])
        uuids = []
        for line in out.splitlines():
            f = _split_terse(line)
            if len(f) >= 2 and f[1] == "802-11-wireless":
                uuids.append(f[0])
        if not uuids:
            return {}
        rc, out = run(["nmcli", "-t", "-f", "connection.uuid,802-11-wireless.ssid",
                       "connection", "show"] + uuids, timeout=8)
        known, uuid = {}, None
        for line in out.splitlines():
            key, _, val = line.partition(":")
            if key == "connection.uuid":
                uuid = val
            elif key == "802-11-wireless.ssid" and uuid and val:
                known.setdefault(val, uuid)
        return known

    @staticmethod
    def connect(ssid, password=None):
        """-> (ok, message)"""
        known = WiFi.known() if password is None else {}
        if ssid in known:
            rc, out = run(["nmcli", "connection", "up", "uuid", known[ssid]], timeout=40)
        elif password:
            # --ask reads the secret from stdin so it never shows up in `ps`
            rc, out = run(["nmcli", "--ask", "dev", "wifi", "connect", ssid],
                          timeout=40, input_text=password + "\n")
        else:
            rc, out = run(["nmcli", "dev", "wifi", "connect", ssid], timeout=40)
        return rc == 0, out.strip()

    @staticmethod
    def disconnect():
        rc, out = run(["nmcli", "-t", "-f", "DEVICE,TYPE", "device"])
        for line in out.splitlines():
            f = _split_terse(line)
            if len(f) >= 2 and f[1] == "wifi":
                run(["nmcli", "device", "disconnect", f[0]])


class Network:
    """VPN profiles and wired (Ethernet) devices – what the Cinnamon network
    applet offered besides Wi-Fi."""

    VPN_TYPES = ("vpn", "wireguard")

    @staticmethod
    def vpns():
        rc, out = run(["nmcli", "-t", "-f", "NAME,UUID,TYPE,ACTIVE", "connection", "show"])
        res = []
        for line in out.splitlines():
            f = _split_terse(line)
            if len(f) >= 4 and f[2] in Network.VPN_TYPES:
                res.append({"name": f[0], "uuid": f[1], "active": f[3] == "yes"})
        return sorted(res, key=lambda v: v["name"].lower())

    @staticmethod
    def set_vpn(uuid, on):
        rc, out = run(["nmcli", "connection", "up" if on else "down", "uuid", uuid],
                      timeout=60)
        return rc == 0, out.strip()

    @staticmethod
    def ethernet():
        rc, out = run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"])
        res = []
        for line in out.splitlines():
            f = _split_terse(line)
            if len(f) >= 4 and f[1] == "ethernet":
                res.append({"device": f[0], "state": f[2], "connection": f[3],
                            "connected": f[2].startswith("connected"),
                            "plugged": f[2] != "unavailable"})
        return res

    @staticmethod
    def set_ethernet(device, on):
        rc, out = run(["nmcli", "device", "connect" if on else "disconnect", device],
                      timeout=30)
        return rc == 0, out.strip()


# --------------------------------------------------------------- Bluetooth
class Bluetooth:
    """BlueZ over D-Bus (gives battery levels); bluetoothctl as fallback."""
    available = have("bluetoothctl")

    @staticmethod
    def _objects():
        """-> BlueZ managed objects dict, or None when BlueZ is not reachable."""
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            res = bus.call_sync("org.bluez", "/", "org.freedesktop.DBus.ObjectManager",
                                "GetManagedObjects", None, None,
                                Gio.DBusCallFlags.NONE, 2000, None)
            return res.unpack()[0]
        except GLib.Error:
            return None

    @staticmethod
    def enabled():
        objs = Bluetooth._objects()
        if objs is not None:
            return any(ifs.get("org.bluez.Adapter1", {}).get("Powered")
                       for ifs in objs.values())
        rc, out = run(["bluetoothctl", "show"], timeout=4)
        return rc == 0 and "Powered: yes" in out

    @staticmethod
    def set_enabled(on):
        if on and have("rfkill"):
            run(["rfkill", "unblock", "bluetooth"])
        run(["bluetoothctl", "power", "on" if on else "off"], timeout=8)

    @staticmethod
    def parse_devices(objs):
        devs = []
        for path, ifs in objs.items():
            dev = ifs.get("org.bluez.Device1")
            if not dev or not dev.get("Paired"):
                continue
            batt = ifs.get("org.bluez.Battery1", {}).get("Percentage")
            devs.append({"mac": dev.get("Address", ""),
                         "name": dev.get("Alias") or dev.get("Name") or dev.get("Address", "?"),
                         "connected": bool(dev.get("Connected")),
                         "icon": dev.get("Icon") or "",
                         "battery": int(batt) if batt is not None else None,
                         "path": path})
        return sorted(devs, key=lambda d: (not d["connected"], d["name"].lower()))

    @staticmethod
    def _devices_cli(which):
        rc, out = run(["bluetoothctl", "devices", which], timeout=4)
        if rc != 0 or not out.strip():
            legacy = {"Paired": "paired-devices"}.get(which)
            if legacy:
                rc, out = run(["bluetoothctl", legacy], timeout=4)
        devs = {}
        for line in out.splitlines():
            m = re.match(r"Device ([0-9A-F:]{17}) (.*)", line.strip())
            if m:
                devs[m.group(1)] = m.group(2)
        return devs

    @staticmethod
    def devices():
        objs = Bluetooth._objects()
        if objs is not None:
            return Bluetooth.parse_devices(objs)
        paired = Bluetooth._devices_cli("Paired")
        connected = Bluetooth._devices_cli("Connected")
        out = [{"mac": mac, "name": name, "connected": mac in connected, "icon": "",
                "battery": None, "path": None} for mac, name in paired.items()]
        return sorted(out, key=lambda d: (not d["connected"], d["name"].lower()))

    @staticmethod
    def status():
        on = Bluetooth.enabled()
        conn = [d for d in Bluetooth.devices() if d["connected"]] if on else []
        return {"enabled": on, "connected": conn}

    @staticmethod
    def describe(dev):
        """'AirPods · 80%'"""
        if dev.get("battery") is None:
            return dev["name"]
        return "%s · %d%%" % (dev["name"], dev["battery"])

    @staticmethod
    def icon_for(dev):
        kind = dev.get("icon", "")
        return {"audio-headset": ("audio-headset-symbolic", "audio-headphones-symbolic"),
                "audio-headphones": ("audio-headphones-symbolic",),
                "audio-card": ("audio-speakers-symbolic",),
                "input-mouse": ("input-mouse-symbolic",),
                "input-keyboard": ("input-keyboard-symbolic",),
                "input-gaming": ("input-gaming-symbolic",),
                "phone": ("phone-symbolic",),
                }.get(kind, ()) + ("bluetooth-active-symbolic", "bluetooth-symbolic")

    # ---- discovery (scan for new devices) and pairing
    _BLUEZ = "org.bluez"

    @staticmethod
    def _system():
        try:
            return Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            return None

    @staticmethod
    def _adapter(objs=None):
        objs = objs if objs is not None else (Bluetooth._objects() or {})
        for path, ifs in sorted(objs.items()):
            if "org.bluez.Adapter1" in ifs:
                return path
        return None

    @staticmethod
    def discovered(objs=None):
        """Nearby devices that aren't paired yet (named ones only, closest first)."""
        objs = objs if objs is not None else Bluetooth._objects()
        out = []
        for path, ifs in (objs or {}).items():
            dev = ifs.get("org.bluez.Device1")
            if not dev or dev.get("Paired") or not dev.get("Name"):
                continue
            out.append({"mac": dev.get("Address", ""), "name": dev.get("Alias") or dev["Name"],
                        "connected": False, "icon": dev.get("Icon") or "", "battery": None,
                        "rssi": dev.get("RSSI"), "path": path})
        return sorted(out, key=lambda d: (d["rssi"] is None, -(d["rssi"] or 0),
                                          d["name"].lower()))

    @staticmethod
    def set_discovery(on):
        """Start/stop scanning. BlueZ ties the scan to this process's bus
        connection, so it also stops by itself if GlassDeck exits."""
        bus, adapter = Bluetooth._system(), Bluetooth._adapter()
        if bus is None or adapter is None:
            return False

        def call(method):
            try:
                bus.call_sync(Bluetooth._BLUEZ, adapter, "org.bluez.Adapter1", method,
                              None, None, Gio.DBusCallFlags.NONE, 5000, None)
                return None
            except GLib.Error as e:
                return str(e)

        def discovering():
            try:
                r = bus.call_sync(Bluetooth._BLUEZ, adapter, "org.freedesktop.DBus.Properties",
                                  "Get", GLib.Variant("(ss)", ("org.bluez.Adapter1",
                                                               "Discovering")),
                                  None, Gio.DBusCallFlags.NONE, 2000, None)
                return bool(r.unpack()[0])
            except GLib.Error:
                return False

        if not on:
            call("StopDiscovery")       # "not scanning" errors don't matter
            return True
        # BlueZ can accept StartDiscovery while a previous scan is still winding
        # down and then end up not scanning: confirm, and retry once.
        for attempt in range(2):
            err = call("StartDiscovery")
            if err and "InProgress" not in err:
                return False
            for _ in range(15):
                if discovering():
                    return True
                time.sleep(0.2)
            call("StopDiscovery")
            time.sleep(0.5)
        return False

    @staticmethod
    def pair(path):
        """Pair, trust and connect a discovered device. -> (ok, message).
        PIN / passkey prompts are shown by the system agent (blueman)."""
        bus = Bluetooth._system()
        if bus is None or not path:
            return False, tr("Bluetooth is unavailable.")

        def call(iface, method, args=None, timeout=10000):
            bus.call_sync(Bluetooth._BLUEZ, path, iface, method, args, None,
                          Gio.DBusCallFlags.NONE, timeout, None)
        try:
            call("org.bluez.Device1", "Pair", timeout=60000)
        except GLib.Error as e:
            if "AlreadyExists" not in str(e):
                return False, Bluetooth._why(e)
        try:
            call("org.freedesktop.DBus.Properties", "Set",
                 GLib.Variant("(ssv)", ("org.bluez.Device1", "Trusted",
                                        GLib.Variant("b", True))))
        except GLib.Error:
            pass
        try:
            call("org.bluez.Device1", "Connect", timeout=20000)
        except GLib.Error as e:
            # paired is what matters; some devices (phones) don't take connections
            return True, tr("Paired. ") + Bluetooth._why(e)
        return True, ""

    @staticmethod
    def _why(err):
        msg = str(err)
        for key, text in (("AuthenticationCanceled", tr("Pairing was cancelled.")),
                          ("AuthenticationFailed", tr("Wrong PIN or the device refused.")),
                          ("AuthenticationTimeout", tr("The device didn't answer in time.")),
                          ("AuthenticationRejected", tr("The device refused to pair.")),
                          ("ConnectionAttemptFailed", tr("Couldn't reach the device.")),
                          ("Timeout", tr("The device didn't answer in time.")),
                          ("InProgress", tr("Already in progress."))):
            if key in msg:
                return text
        return tr("Couldn't pair with the device.")

    @staticmethod
    def set_connected(mac, connect):
        rc, out = run(["bluetoothctl", "connect" if connect else "disconnect", mac],
                      timeout=20)
        return rc == 0


# ----------------------------------------------------------- Airplane mode
class Airplane:
    available = have("rfkill")

    @staticmethod
    def enabled():
        rc, out = run(["rfkill", "-J", "-o", "TYPE,SOFT"])
        try:
            devs = next(iter(json.loads(out).values()))
        except (ValueError, StopIteration, AttributeError):
            return False
        return bool(devs) and all(d.get("soft") == "blocked" for d in devs)

    @staticmethod
    def set_enabled(on):
        run(["rfkill", "block" if on else "unblock", "all"])


# ------------------------------------------------------------ Focus / DND
class Focus:
    _gs = GSetting("org.cinnamon.desktop.notifications", "display-notifications")
    available = _gs.available

    @classmethod
    def enabled(cls):
        return cls._gs.get() is False

    @classmethod
    def set_enabled(cls, on):
        cls._gs.set_bool(not on)


# ------------------------------------------------------------- Night light
class NightLight:
    _enabled = GSetting("org.cinnamon.settings-daemon.plugins.color",
                        "night-light-enabled")
    _mode = GSetting("org.cinnamon.settings-daemon.plugins.color",
                     "night-light-schedule-mode")
    available = _enabled.available

    @classmethod
    def enabled(cls):
        return bool(cls._enabled.get())

    @classmethod
    def schedule(cls):
        return cls._mode.get() if cls._mode.available else None

    @classmethod
    def set_enabled(cls, on):
        cls._enabled.set_bool(on)


# --------------------------------------------------------------- Dark mode
def text_scaling_factor():
    """The system text-scaling factor (Settings > Fonts), 1.0 when unknown."""
    try:
        return float(Gio.Settings.new("org.cinnamon.desktop.interface").get_double("text-scaling-factor")) or 1.0
    except (GLib.Error, TypeError):
        return 1.0


class Appearance:
    _scheme = GSetting("org.x.apps.portal", "color-scheme")
    _gtk = GSetting("org.cinnamon.desktop.interface", "gtk-theme")
    _cinnamon = GSetting("org.cinnamon.theme", "name")
    available = _scheme.available or _gtk.available

    _theme_cache = {}

    @classmethod
    def theme_colors(cls):
        """What the GTK theme in use really looks like: {"dark": bool,
        "accent": "#rrggbb"} or None. Read from the theme's own window
        background and selection colour, so it is right for any theme
        (MacMint-Dark, Nordic, Adwaita-dark…), not just names with "dark"."""
        try:
            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk
            name = Gtk.Settings.get_default().get_property("gtk-theme-name")
            if name in cls._theme_cache:
                return cls._theme_cache[name]
            ctx = Gtk.Window().get_style_context()

            def rgb(color_name):
                ok, c = ctx.lookup_color(color_name)
                return (c.red, c.green, c.blue) if ok else None
            bg = rgb("theme_bg_color") or rgb("bg_color")
            if bg is None:
                return None
            lin = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
            lum = 0.2126 * lin(bg[0]) + 0.7152 * lin(bg[1]) + 0.0722 * lin(bg[2])
            sel = rgb("theme_selected_bg_color") or rgb("selected_bg_color")
            res = {"dark": lum < 0.18,
                   "accent": "#%02x%02x%02x" % tuple(round(v * 255) for v in sel) if sel else None}
            cls._theme_cache[name] = res
            return res
        except (ImportError, ValueError, AttributeError, TypeError):
            return None

    @classmethod
    def is_dark(cls):
        tc = cls.theme_colors()
        if tc is not None:
            return tc["dark"]
        if cls._scheme.available and cls._scheme.get() == "prefer-dark":
            return True
        name = (cls._gtk.get() or "") if cls._gtk.available else ""
        return "dark" in name.lower()

    @staticmethod
    def _theme_exists(name, kind):
        dirs = [os.path.expanduser("~/.themes"),
                os.path.expanduser("~/.local/share/themes"), "/usr/share/themes"]
        sub = {"gtk": "gtk-3.0", "cinnamon": "cinnamon"}[kind]
        return any(os.path.isdir(os.path.join(d, name, sub)) for d in dirs)

    @classmethod
    def _variant(cls, name, dark, kind):
        """Mint-Y-Blue <-> Mint-Y-Dark-Blue, WhiteSur-Light <-> WhiteSur-Dark…"""
        if not name:
            return None
        cands = []
        if dark:
            cands += [re.sub(r"(?i)-light", "-Dark", name),
                      re.sub(r"^(Mint-[XYL])(-|$)", r"\1-Dark\2", name),
                      name + "-Dark", name + "-dark"]
        else:
            cands += [re.sub(r"(?i)-dark(er)?", "-Light", name),
                      re.sub(r"(?i)-dark(er)?", "", name)]
        for c in cands:
            if c and c != name and cls._theme_exists(c, kind):
                return c
        return None

    @classmethod
    def _macmint(cls, name, dark, kind):
        """MacMint themes: MacMint-Light[-accent] is the light one, MacMint-Matte[-accent]
        the dark one (MacMint-Black too). Keep the accent colour when switching."""
        m = re.match(r"^MacMint-(Light|Matte|Black)(-[0-9a-fA-F]{6})?$", name or "")
        if not m:
            return None
        if dark and m.group(1) in ("Matte", "Black"):
            return name
        if not dark and m.group(1) == "Light":
            return name
        accent = m.group(2) or ""
        order = ["MacMint-Matte", "MacMint-Black"] if dark else ["MacMint-Light"]
        for base in order:
            for cand in (base + accent, base):
                if cls._theme_exists(cand, kind):
                    return cand
        return None

    MACMINT_CFG = os.path.expanduser("~/.config/macmint/config.json")

    @classmethod
    def macmint_managed(cls):
        """MacMint is installed and is what dresses this desktop."""
        cur = (cls._gtk.get() or "") if cls._gtk.available else ""
        return bool(shutil.which("macmint-apply") and os.path.exists(cls.MACMINT_CFG)
                    and re.match(r"^(MacMint|WhiteSur)", cur))

    @classmethod
    def _macmint_apply(cls, dark):
        """Do what MacMint Settings' Apply button does: write the mode (Dark uses its
        matte style unless another dark style was chosen) and run macmint-apply, which
        switches the GTK, window and icon themes, GTK4 apps, corners... together."""
        try:
            with open(cls.MACMINT_CFG) as f:
                cfg = json.load(f)
        except (OSError, ValueError):
            cfg = {}
        cfg["mode"] = "dark" if dark else "light"
        if dark and cfg.get("dark_style") not in ("standard", "matte", "black"):
            cfg["dark_style"] = "matte"
        tmp = cls.MACMINT_CFG + ".tmp"
        with open(tmp, "w") as f:
            json.dump(cfg, f, indent=2)
        os.replace(tmp, cls.MACMINT_CFG)
        subprocess.run(["macmint-apply", "--quiet"], capture_output=True, timeout=180,
                       env=dict(os.environ, MACMINT_SKIP_PREVIOUS="1"))

    @classmethod
    def set_dark(cls, dark, done=None):
        """Dark or light. With MacMint it runs in the background (macmint-apply
        takes a few seconds) and done() is called afterwards on the main loop."""
        if cls.macmint_managed():
            in_thread(cls._macmint_apply, (lambda _r: done()) if done else None, dark)
            return
        cls._set_dark_plain(dark)
        if done:
            done()

    @classmethod
    def _set_dark_plain(cls, dark):
        if cls._scheme.available:
            cls._scheme.set_string("prefer-dark" if dark else "prefer-light")
        for gs, kind in ((cls._gtk, "gtk"), (cls._cinnamon, "cinnamon")):
            if gs.available:
                cur = gs.get()
                mm = cls._macmint(cur, dark, kind) if (cur or "").startswith("MacMint") else None
                if mm is not None:
                    if mm != cur:
                        gs.set_string(mm)
                elif ("dark" in (cur or "").lower()) != dark:
                    other = cls._variant(cur, dark, kind)
                    if other:
                        gs.set_string(other)
        Gio.Settings.sync()

    @classmethod
    def connect(cls, callback):
        for gs in (cls._scheme, cls._gtk):
            if gs.available:
                gs.settings.connect("changed::" + gs.key, lambda *a: callback())


# -------------------------------------------------------------- Brightness
class _CsdPower:
    BUS = "org.cinnamon.SettingsDaemon.Power"
    PATH = "/org/cinnamon/SettingsDaemon/Power"

    def __init__(self, iface):
        self.iface = self.BUS + "." + iface
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            self.bus = None

    def _call(self, method, params=None):
        if self.bus is None:
            return None
        try:
            res = self.bus.call_sync(self.BUS, self.PATH, self.iface, method,
                                     params, None, Gio.DBusCallFlags.NONE, 2000, None)
            return res.unpack()[0]
        except GLib.Error:
            return None

    def get(self):
        return self._call("GetPercentage")

    def set(self, pct):
        return self._call("SetPercentage",
                          GLib.Variant("(u)", (int(max(0, min(100, pct))),)))

    def step(self, up):
        """One step of the hardware key (Cinnamon's own step size) -> new %."""
        return self._call("StepUp" if up else "StepDown")


class Brightness:
    _screen = _CsdPower("Screen")
    _keyboard = _CsdPower("Keyboard")

    @classmethod
    def screen_available(cls):
        return cls._screen.get() is not None

    @classmethod
    def get(cls):
        return cls._screen.get()

    @classmethod
    def set(cls, pct):
        # never go fully black from a slider
        cls._screen.set(max(1, pct))

    @classmethod
    def step(cls, up):
        return cls._screen.step(up)

    @classmethod
    def keyboard_step(cls, up):
        return cls._keyboard.step(up)

    @classmethod
    def keyboard_available(cls):
        return cls._keyboard.get() is not None or os.path.exists(
            "/sys/class/leds/tpacpi::kbd_backlight")

    @classmethod
    def keyboard_get(cls):
        return cls._keyboard.get()

    @classmethod
    def keyboard_set(cls, pct):
        cls._keyboard.set(pct)


# ------------------------------------------------------------------- Sound
class Sound:
    available = have("pactl")

    @staticmethod
    def get():
        """-> (volume_percent, muted)"""
        rc, out = run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"])
        m = re.search(r"(\d+)%", out)
        vol = int(m.group(1)) if m else 0
        rc, out = run(["pactl", "get-sink-mute", "@DEFAULT_SINK@"])
        return vol, "yes" in out

    @staticmethod
    def set(pct):
        run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "%d%%" % pct])
        if pct > 0:
            run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "0"])

    @staticmethod
    def toggle_mute():
        run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"])

    @staticmethod
    def step(delta):
        """Volume key: move by delta percent (like Cinnamon: capped at 100
        unless amplified volume is allowed, unmutes when raising)
        -> (volume, muted)."""
        vol, muted = Sound.get()
        top = 100
        try:
            if Gio.Settings.new("org.cinnamon.desktop.sound").get_boolean(
                    "allow-amplified-volume"):
                top = 150
        except (GLib.Error, TypeError):
            pass
        new = max(0, vol + delta)
        if delta > 0:
            new = min(new, max(top, vol))      # never push above the limit
        run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "%d%%" % new])
        if delta > 0:
            run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "0"])
            muted = False
        return new, muted

    @staticmethod
    def outputs():
        rc, default = run(["pactl", "get-default-sink"])
        default = default.strip()
        rc, out = run(["pactl", "-f", "json", "list", "sinks"])
        try:
            sinks = json.loads(out)
        except ValueError:
            sinks = []
        res = []
        for s in sinks:
            ports = [p for p in s.get("ports", [])
                     if p.get("availability") != "not available"]
            if s.get("ports") and not ports:
                continue  # e.g. HDMI outputs with nothing plugged in
            res.append({"name": s.get("name"),
                        "label": s.get("description") or s.get("name"),
                        "active": s.get("name") == default})
        return res

    @staticmethod
    def set_output(name):
        run(["pactl", "set-default-sink", name])

    # ---- per-application volume (what the Cinnamon sound applet offered)
    @staticmethod
    def apps():
        rc, out = run(["pactl", "-f", "json", "list", "sink-inputs"])
        try:
            streams = json.loads(out)
        except ValueError:
            return []
        res = []
        for s in streams:
            p = s.get("properties", {})
            if p.get("media.role") in ("event", "filter"):
                continue                     # notification blips, effects
            vols = [int(str(c.get("value_percent", "0")).rstrip("%") or 0)
                    for c in (s.get("volume") or {}).values()]
            name = p.get("application.name") or p.get("application.process.binary") or "App"
            res.append({"index": s.get("index"), "name": name,
                        "media": p.get("media.name") or "",
                        "icon": p.get("application.icon_name") or
                        (p.get("application.process.binary") or "").lower(),
                        "volume": max(vols) if vols else 0,
                        "muted": bool(s.get("mute")),
                        "playing": not s.get("corked", False),
                        "pid": int(p.get("application.process.id") or 0),
                        "binary": (p.get("application.process.binary") or "").lower()})
        return res

    @staticmethod
    def app_set(index, pct):
        run(["pactl", "set-sink-input-volume", str(index), "%d%%" % pct])
        if pct > 0:
            run(["pactl", "set-sink-input-mute", str(index), "0"])

    @staticmethod
    def app_toggle_mute(index):
        run(["pactl", "set-sink-input-mute", str(index), "toggle"])

    # ---- microphone (default source)
    @staticmethod
    def mic_get():
        """-> (volume_percent, muted) or None when there is no microphone."""
        rc, out = run(["pactl", "get-source-volume", "@DEFAULT_SOURCE@"])
        m = re.search(r"(\d+)%", out)
        if rc != 0 or not m:
            return None
        rc, mute = run(["pactl", "get-source-mute", "@DEFAULT_SOURCE@"])
        return int(m.group(1)), "yes" in mute

    @staticmethod
    def mic_set(pct):
        run(["pactl", "set-source-volume", "@DEFAULT_SOURCE@", "%d%%" % pct])
        if pct > 0:
            run(["pactl", "set-source-mute", "@DEFAULT_SOURCE@", "0"])

    @staticmethod
    def mic_toggle_mute():
        run(["pactl", "set-source-mute", "@DEFAULT_SOURCE@", "toggle"])

    @staticmethod
    def is_monitor(src):
        return (src.get("name", "").endswith(".monitor") or
                (src.get("description") or "").startswith("Monitor of"))

    @staticmethod
    def inputs():
        rc, default = run(["pactl", "get-default-source"])
        default = default.strip()
        rc, out = run(["pactl", "-f", "json", "list", "sources"])
        try:
            sources = json.loads(out)
        except ValueError:
            sources = []
        res = []
        for s in sources:
            if Sound.is_monitor(s):
                continue
            ports = [p for p in s.get("ports", [])
                     if p.get("availability") != "not available"]
            if s.get("ports") and not ports and s.get("name") != default:
                continue          # e.g. headset mic with nothing plugged in
            res.append({"name": s.get("name"),
                        "label": s.get("description") or s.get("name"),
                        "active": s.get("name") == default})
        return res

    @staticmethod
    def set_input(name):
        run(["pactl", "set-default-source", name])


# ------------------------------------------------------------ Now Playing
class MediaPlayers:
    """MPRIS2 over D-Bus (Spotify, browsers, Rhythmbox, Celluloid, VLC…)."""
    PREFIX = "org.mpris.MediaPlayer2."
    PATH = "/org/mpris/MediaPlayer2"
    PLAYER = "org.mpris.MediaPlayer2.Player"

    def __init__(self):
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            self.bus = None

    def _names(self):
        if self.bus is None:
            return []
        try:
            res = self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                     "org.freedesktop.DBus", "ListNames", None, None,
                                     Gio.DBusCallFlags.NONE, 1000, None)
        except GLib.Error:
            return []
        return [n for n in res.unpack()[0] if n.startswith(self.PREFIX)]

    def _props(self, name):
        try:
            res = self.bus.call_sync(name, self.PATH, "org.freedesktop.DBus.Properties",
                                     "GetAll", GLib.Variant("(s)", (self.PLAYER,)),
                                     None, Gio.DBusCallFlags.NONE, 800, None)
            return res.unpack()[0]
        except GLib.Error:
            return None

    def current(self):
        """-> dict(name,title,artist,art,playing) for the most relevant player."""
        found = self.players()
        return next((p for p in found if p["playing"]), found[0] if found else None)

    def players(self):
        """Every player that has something loaded, as the dicts of current()."""
        found = []
        for name in self._names():
            props = self._props(name)
            if not props:
                continue
            meta = props.get("Metadata", {}) or {}
            artist = meta.get("xesam:artist") or []
            if isinstance(artist, str):
                artist = [artist]
            info = {"bus": name,
                    "app": name[len(self.PREFIX):].split(".")[0].capitalize(),
                    "title": meta.get("xesam:title") or "",
                    "artist": ", ".join(artist),
                    "art": meta.get("mpris:artUrl") or "",
                    "playing": props.get("PlaybackStatus") == "Playing",
                    # the app's own volume (VLC, Rhythmbox, Spotify…). Browsers
                    # report a fixed 1.0 and ignore changes: they get None
                    "volume": (float(props["Volume"]) if "Volume" in props
                               and props.get("CanControl", True)
                               and not self.is_browser(name) else None)}
            if info["title"]:
                found.append(info)
        return found

    @staticmethod
    def pick(found, shown):
        """The player for the big tile: the one already shown while it plays,
        else one that is playing, else the one already shown."""
        mine = next((p for p in found if p["bus"] == shown), None)
        if mine and mine["playing"]:
            return mine
        return next((p for p in found if p["playing"]), mine or (found[0] if found else None))

    BROWSERS = set(BUS_TO_BROWSERS) | {"firefox", "librewolf", "zen", "floorp"}

    @classmethod
    def is_browser(cls, bus):
        return bus[len(cls.PREFIX):].split(".")[0].lower() in cls.BROWSERS

    def set_player_volume(self, bus, value):
        """MPRIS Volume (0..1): moves the app's own volume slider."""
        if self.bus is None or not bus:
            return
        try:
            self.bus.call_sync(bus, self.PATH, "org.freedesktop.DBus.Properties", "Set",
                               GLib.Variant("(ssv)", (self.PLAYER, "Volume",
                                                      GLib.Variant("d", value))),
                               None, Gio.DBusCallFlags.NONE, 1000, None)
        except GLib.Error:
            pass

    def command(self, bus, method):
        if self.bus is None or not bus:
            return
        self.bus.call(bus, self.PATH, self.PLAYER, method, None, None,
                      Gio.DBusCallFlags.NONE, 1000, None, None, None)

    def _get(self, bus, iface, prop):
        try:
            res = self.bus.call_sync(bus, self.PATH, "org.freedesktop.DBus.Properties",
                                     "Get", GLib.Variant("(ss)", (iface, prop)), None,
                                     Gio.DBusCallFlags.NONE, 800, None)
            return res.unpack()[0]
        except GLib.Error:
            return None

    def _pid(self, bus):
        try:
            res = self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                     "org.freedesktop.DBus", "GetConnectionUnixProcessID",
                                     GLib.Variant("(s)", (bus,)), None,
                                     Gio.DBusCallFlags.NONE, 800, None)
            return res.unpack()[0]
        except GLib.Error:
            return None

    def raise_player(self, bus, title):
        """Bring the app that is playing to the front.

        1. MPRIS Raise() when the player supports it (Spotify, VLC, Rhythmbox…);
        2. otherwise find its X11 window – browsers (YouTube…) report
           CanRaise=false – by process id, app name and the track title,
           which browsers put in the window title of the playing tab."""
        if self.bus is None or not bus:
            return False
        # 0. browsers with the GlassDeck extension: switch to the exact tab
        app = bus[len(self.PREFIX):].split(".")[0].lower()
        bridge = getattr(self, "bridge", None)
        if bridge is not None and app in BUS_TO_BROWSERS:
            res = bridge.focus_tab(title, BUS_TO_BROWSERS[app])
            if res is not None:
                time.sleep(0.15)          # let the window title follow the tab
                X11Windows.activate_best(self._pid(bus), self._app_names(bus),
                                         res.get("tabTitle") or title)
                return True
        if self._get(bus, "org.mpris.MediaPlayer2", "CanRaise"):
            try:
                self.bus.call_sync(bus, self.PATH, "org.mpris.MediaPlayer2", "Raise", None,
                                   None, Gio.DBusCallFlags.NONE, 1500, None)
            except GLib.Error:
                pass
            else:
                # some players (e.g. Spotify) accept Raise() but do nothing;
                # activating the window as well is harmless
                X11Windows.activate_best(self._pid(bus), self._app_names(bus), title)
                return True
        return X11Windows.activate_best(self._pid(bus), self._app_names(bus), title)

    @staticmethod
    def _ancestors(pid, depth=12):
        out = set()
        while pid > 1 and depth > 0 and pid not in out:
            out.add(pid)
            try:
                with open("/proc/%d/stat" % pid) as f:
                    pid = int(f.read().rsplit(")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                break
            depth -= 1
        return out

    def streams(self, bus):
        """The player's own sound streams (PulseAudio sink inputs).

        Browsers and Spotify play from a child process of the one that owns
        the MPRIS name, so a stream belongs to the player when the player's
        pid is among the stream process's ancestors; Flatpak apps (other pid
        namespace) fall back to matching the app name."""
        if not Sound.available or not bus:
            return []
        apps = Sound.apps()
        pid = self._pid(bus)
        mine = [a for a in apps if pid and a["pid"] and pid in self._ancestors(a["pid"])]
        if not mine:
            names = self._app_names(bus)
            mine = [a for a in apps
                    if a["binary"] in names or a["name"].lower() in names
                    or a["name"].lower().replace(" ", "-") in names]
        return mine

    @staticmethod
    def set_volume(streams, pct):
        for a in streams:
            Sound.app_set(a["index"], pct)

    def _app_names(self, bus):
        names = set()
        # org.mpris.MediaPlayer2.chromium.instance123 -> "chromium"
        names.add(bus[len(self.PREFIX):].split(".")[0].lower())
        entry = self._get(bus, "org.mpris.MediaPlayer2", "DesktopEntry")
        if entry:
            names.add(entry.split("/")[-1].replace(".desktop", "").lower())
        ident = self._get(bus, "org.mpris.MediaPlayer2", "Identity")
        if ident:
            names.add(ident.lower())
        if "chromium" in names:               # Chrome registers as "chromium"
            names.update(("google-chrome", "chrome", "google chrome"))
        return {n for n in names if n}


class X11Windows:
    """Find and activate top-level windows through EWMH (python3-xlib)."""

    _disp = None     # persistent connection for the (main-thread) fullscreen check

    @classmethod
    def fullscreen_in(cls, gx, gy, gw, gh):
        """True when the focused window is full-screen on the given monitor
        (video player, game, browser video in full screen…)."""
        try:
            from Xlib import X, display
        except ImportError:
            return False
        try:
            if cls._disp is None:
                cls._disp = display.Display()
            d = cls._disp
            root = d.screen().root
            atom = d.intern_atom
            act = root.get_full_property(atom("_NET_ACTIVE_WINDOW"), X.AnyPropertyType)
            if not act or not act.value[0]:
                return False
            win = d.create_resource_object("window", act.value[0])
            state = win.get_full_property(atom("_NET_WM_STATE"), X.AnyPropertyType)
            if not state or atom("_NET_WM_STATE_FULLSCREEN") not in state.value:
                return False
            geo = win.get_geometry()
            pos = win.translate_coords(root, 0, 0)
            cx = -pos.x + geo.width // 2
            cy = -pos.y + geo.height // 2
            return gx <= cx < gx + gw and gy <= cy < gy + gh
        except Exception:
            cls._disp = None        # reconnect next time
            return False

    @classmethod
    def frames(cls):
        """[(x, y, w, h, id)] in screen pixels of the windows visible on this
        workspace, topmost first: the frame as seen, without invisible shadows.
        id is the window the compositor draws (the WM frame), for pixels()."""
        try:
            from Xlib import X, display
            d = display.Display()
        except Exception:
            return []
        try:
            root = d.screen().root
            atom = d.intern_atom

            def prop(win, name):
                got = win.get_full_property(atom(name), X.AnyPropertyType)
                return list(got.value) if got else []
            desk = (prop(root, "_NET_CURRENT_DESKTOP") or [0])[0]
            skip_types = {atom("_NET_WM_WINDOW_TYPE_DESKTOP"), atom("_NET_WM_WINDOW_TYPE_DOCK")}
            out = []
            for wid in reversed(prop(root, "_NET_CLIENT_LIST_STACKING")):
                try:
                    win = d.create_resource_object("window", wid)
                    if atom("_NET_WM_STATE_HIDDEN") in prop(win, "_NET_WM_STATE") \
                            or skip_types & set(prop(win, "_NET_WM_WINDOW_TYPE")) \
                            or (prop(win, "_NET_WM_DESKTOP") or [desk])[0] not in (desk, 0xFFFFFFFF):
                        continue
                    geo = win.get_geometry()
                    pos = win.translate_coords(root, 0, 0)
                    x, y, w, h = -pos.x, -pos.y, geo.width, geo.height
                    shadow = prop(win, "_GTK_FRAME_EXTENTS")          # left, right, top, bottom
                    frame = prop(win, "_NET_FRAME_EXTENTS")
                    if len(shadow) == 4:
                        x, y = x + shadow[0], y + shadow[2]
                        w, h = w - shadow[0] - shadow[1], h - shadow[2] - shadow[3]
                    elif len(frame) == 4:
                        x, y = x - frame[0], y - frame[2]
                        w, h = w + frame[0] + frame[1], h + frame[2] + frame[3]
                    if w > 1 and h > 1:
                        top = win
                        for _ in range(8):
                            parent = top.query_tree().parent
                            if parent.id == root.id:
                                break
                            top = parent
                        out.append((x, y, w, h, top.id))
                except Exception:               # closed while we were looking
                    continue
            return out
        except Exception:
            return []
        finally:
            d.close()

    @staticmethod
    def pixels(wid, x, y, w, h):
        """That window's own pixels inside the screen rectangle, even where
        other windows cover it (the compositor keeps them).
        -> (x, y, w, h, depth, BGRA bytes) or None."""
        try:
            from Xlib import X, display
            d = display.Display()
        except Exception:
            return None
        try:
            screen = d.screen()
            win = d.create_resource_object("window", wid)
            geo = win.get_geometry()
            pos = win.translate_coords(screen.root, 0, 0)
            ox, oy = -pos.x, -pos.y
            left, top = max(x, ox, 0), max(y, oy, 0)
            right = min(x + w, ox + geo.width, screen.width_in_pixels)
            bottom = min(y + h, oy + geo.height, screen.height_in_pixels)
            if right <= left or bottom <= top or geo.depth not in (24, 32):
                return None
            got = win.get_image(left - ox, top - oy, right - left, bottom - top,
                                X.ZPixmap, 0xffffffff)
            if len(got.data) != (right - left) * (bottom - top) * 4:
                return None
            return left, top, right - left, bottom - top, geo.depth, got.data
        except Exception:
            return None
        finally:
            d.close()

    @staticmethod
    def _ancestors(pid):
        chain = []
        while pid and pid > 1 and len(chain) < 32:
            chain.append(pid)
            try:
                with open("/proc/%d/stat" % pid) as fh:
                    pid = int(fh.read().rsplit(")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                break
        return chain

    @classmethod
    def activate_best(cls, pid, app_names, title):
        try:
            from Xlib import X, display, protocol
        except ImportError:
            return False
        try:
            d = display.Display()
        except Exception:
            return False
        try:
            root = d.screen().root
            atom = d.intern_atom
            clients = root.get_full_property(atom("_NET_CLIENT_LIST"), X.AnyPropertyType)
            if not clients:
                return False
            pids = set(cls._ancestors(pid)) if pid else set()
            title_l = (title or "").lower()
            best, best_score = None, 0
            for wid in clients.value:
                win = d.create_resource_object("window", wid)
                try:
                    wpid = win.get_full_property(atom("_NET_WM_PID"), X.AnyPropertyType)
                    name = win.get_full_property(atom("_NET_WM_NAME"), atom("UTF8_STRING"))
                    wclass = win.get_wm_class() or ()
                except Exception:
                    continue
                wname = name.value.decode("utf-8", "replace").lower() if name else ""
                wclass = " ".join(wclass).lower()
                score = 0
                if wpid and wpid.value[0] in pids:
                    score += 4
                if any(n in wclass for n in app_names):
                    score += 3
                if title_l and title_l[:40] in wname:
                    score += 5            # the tab that is playing is in front here
                if score > best_score:
                    best, best_score = win, score
            if best is None or best_score < 3:
                return False
            # un-minimise / switch workspace / focus: ask the WM politely
            ev = protocol.event.ClientMessage(
                window=best, client_type=atom("_NET_ACTIVE_WINDOW"),
                data=(32, [2, X.CurrentTime, 0, 0, 0]))
            root.send_event(ev, event_mask=X.SubstructureRedirectMask |
                            X.SubstructureNotifyMask)
            d.flush()
            return True
        finally:
            d.close()


# ----------------------------------------------------------------- Battery
class Battery:
    def __init__(self):
        try:
            self.proxy = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None,
                "org.freedesktop.UPower",
                "/org/freedesktop/UPower/devices/DisplayDevice",
                "org.freedesktop.UPower.Device", None)
        except GLib.Error:
            self.proxy = None

    def get(self):
        """-> (percent, charging) or None when there is no battery."""
        if self.proxy is None:
            return None
        present = self.proxy.get_cached_property("IsPresent")
        pct = self.proxy.get_cached_property("Percentage")
        state = self.proxy.get_cached_property("State")
        if not present or not present.unpack() or pct is None:
            return None
        return int(round(pct.unpack())), state is not None and state.unpack() in (1, 4)


# ----------------------------------------------------------------- Actions
class Screenshot:
    """Cinnamon's built-in screenshot service (org.gnome.Shell.Screenshot).

    gnome-screenshot on Mint 22 can exit without saving anything, so GlassDeck
    talks to the compositor directly."""
    NAME = "org.gnome.Shell.Screenshot"
    PATH = "/org/gnome/Shell/Screenshot"

    @classmethod
    def _bus(cls):
        try:
            return Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            return None

    @classmethod
    def available(cls):
        bus = cls._bus()
        if bus is None:
            return False
        try:
            r = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                              "org.freedesktop.DBus", "NameHasOwner",
                              GLib.Variant("(s)", (cls.NAME,)), GLib.VariantType.new("(b)"),
                              Gio.DBusCallFlags.NONE, 1000, None)
            return r.unpack()[0]
        except GLib.Error:
            return False

    @staticmethod
    def folder():
        """Where screenshots go: the folder chosen in Settings, else Pictures."""
        try:
            with open(CONFIG_PATH, encoding="utf-8") as fh:
                chosen = json.load(fh).get("save_folder") or ""
        except (OSError, ValueError, AttributeError):
            chosen = ""
        chosen = os.path.expanduser(chosen) if isinstance(chosen, str) else ""
        if chosen:
            try:
                os.makedirs(chosen, exist_ok=True)
                if os.access(chosen, os.W_OK):
                    return chosen
            except OSError:
                pass                            # not usable: fall back to Pictures
        return GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) \
            or os.path.expanduser("~")

    @staticmethod
    def new_path():
        folder = Screenshot.folder()
        os.makedirs(folder, exist_ok=True)
        name = time.strftime("Screenshot from %Y-%m-%d %H-%M-%S")
        path = os.path.join(folder, name + ".png")
        n = 2
        while os.path.exists(path):
            path = os.path.join(folder, "%s (%d).png" % (name, n))
            n += 1
        return path

    # Cinnamon's screenshot shortcuts -> (kind, clipboard only)
    KEYS = {"screenshot": ("screen", False), "screenshot-clip": ("screen", True),
            "window-screenshot": ("window", False), "window-screenshot-clip": ("window", True),
            "area-screenshot": ("area", False), "area-screenshot-clip": ("area", True)}

    @classmethod
    def shortcuts(cls):
        """-> [(accelerator, kind, clip_only)] from Cinnamon's keyboard settings."""
        out = []
        schema = "org.cinnamon.desktop.keybindings.media-keys"
        src = Gio.SettingsSchemaSource.get_default()
        if src is None or src.lookup(schema, True) is None:
            return [("Print", "screen", False), ("<Shift>Print", "area", False),
                    ("<Alt>Print", "window", False)]
        settings = Gio.Settings.new(schema)
        keys = settings.props.settings_schema.list_keys()
        for key, (kind, clip) in cls.KEYS.items():
            if key in keys:
                for accel in settings.get_strv(key):
                    out.append((accel, kind, clip))
        return out

    @classmethod
    def capture(cls, kind, done, path=None):
        """kind: 'screen' | 'window' | 'area'. Calls done(path or None)."""
        bus = cls._bus()
        if bus is None:
            return done(None)
        path = path or cls.new_path()

        def call(method, args, sig, cb):
            bus.call(cls.NAME, cls.PATH, cls.NAME, method, args, GLib.VariantType.new(sig),
                     Gio.DBusCallFlags.NONE, GLib.MAXINT, None, cb)

        def saved(b, res):
            try:
                ok, used = b.call_finish(res).unpack()
            except GLib.Error:
                ok, used = False, None
            done(used if ok and used and os.path.exists(used) else None)

        if kind == "screen":
            call("Screenshot", GLib.Variant("(bbs)", (False, True, path)), "(bs)", saved)
        elif kind == "window":
            call("ScreenshotWindow", GLib.Variant("(bbbs)", (True, False, True, path)),
                 "(bs)", saved)
        else:
            def selected(b, res):
                try:
                    x, y, w, h = b.call_finish(res).unpack()
                except GLib.Error:          # Esc / cancelled
                    return done(None)
                if w < 2 or h < 2:
                    return done(None)
                call("ScreenshotArea", GLib.Variant("(iiiibs)", (x, y, w, h, True, path)),
                     "(bs)", saved)
            call("SelectArea", None, "(iiii)", selected)


def screenshot():
    if have("gnome-screenshot"):
        return spawn(["gnome-screenshot", "-i"])
    if have("xfce4-screenshooter"):
        return spawn(["xfce4-screenshooter"])
    return False


def lock_screen():
    if have("cinnamon-screensaver-command"):
        return spawn(["cinnamon-screensaver-command", "--lock"])
    return spawn(["loginctl", "lock-session"])


def open_settings(panel=None):
    if have("cinnamon-settings"):
        return spawn(["cinnamon-settings"] + ([panel] if panel else []))
    return False


# ------------------------------------------------------- external displays
class Displays:
    """Laptop screen / Duplicate / Extend / External only, like Windows' Win+P.

    Talks to Muffin's DisplayConfig (the API Cinnamon's own Display settings
    use). A change is applied persistently, so Muffin remembers it for this
    set of screens and Cinnamon asks "Keep these display settings?", which
    reverts by itself if the new picture never shows up (a dead projector)."""
    NAME = "org.cinnamon.Muffin.DisplayConfig"
    PATH = "/org/cinnamon/Muffin/DisplayConfig"
    MODES = (
        ("builtin", tr("Laptop Screen Only"), tr("Turn the other screens off")),
        ("mirror", tr("Duplicate"), tr("Show the same picture on every screen")),
        ("extend", tr("Extend"), tr("Spread the desktop across the screens")),
        ("external", tr("Second Screen Only"), tr("Turn the laptop screen off")),
    )

    @classmethod
    def _call(cls, method, args=None):
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        return bus.call_sync(cls.NAME, cls.PATH, cls.NAME, method, args, None,
                             Gio.DBusCallFlags.NONE, 5000, None).unpack()

    @classmethod
    def state(cls):
        try:
            return cls._call("GetCurrentState")
        except GLib.Error:
            return None

    @staticmethod
    def screens(state):
        """[(spec, name, builtin, modes)] for every connected monitor."""
        out = []
        for spec, modes, props in state[1]:
            builtin = bool(props.get("is-builtin"))
            name = props.get("display-name") or spec[0]
            out.append((tuple(spec), name, builtin, modes))
        return out

    @classmethod
    def current(cls, state):
        """Which of MODES the screens are in now (None: one screen only)."""
        scr = cls.screens(state)
        if len(scr) < 2:
            return None
        builtin = {s[0] for s in scr if s[2]}
        logical = state[2]
        shown = {tuple(m) for lm in logical for m in lm[5]}
        if builtin and not (builtin & shown):
            return "external"
        if any(len(lm[5]) > 1 for lm in logical):
            return "mirror"
        if len(logical) > 1:
            return "extend"
        return "builtin" if builtin & shown else "external"

    @staticmethod
    def _best(modes, size=None):
        """The mode to use: the preferred one, else the current, else the
        largest; with size, the fastest mode of exactly that size."""
        if size:
            same = [m for m in modes if (m[1], m[2]) == size]
            return max(same, key=lambda m: (bool(m[6].get("is-preferred")), m[3]),
                       default=None)
        for flag in ("is-preferred", "is-current"):
            for m in modes:
                if m[6].get(flag):
                    return m
        return max(modes, key=lambda m: (m[1] * m[2], m[3]))

    @staticmethod
    def _scale(state, modes, own=False):
        """The scale for the chosen modes: the one in use now, or with own
        the screens' own preferred scale (a 1080p projector shouldn't get
        the 200% of a HiDPI laptop); 1.0 when a mode can't do it."""
        want = state[2][0][2] if state[2] else 1.0
        if own:
            want = min(m[4] for m in modes) or 1.0
        for s in (want, 1.0):
            picks = [min(m[5], key=lambda x: abs(x - s)) for m in modes]
            if all(abs(p - s) < 0.01 for p in picks):
                return picks[0]
        return 1.0

    @classmethod
    def plans(cls, state, mode):
        """Candidate logical-monitor layouts for mode (the layout width of a
        screen depends on Muffin's layout mode, so offer both and let Muffin's
        verify pick)."""
        scr = cls.screens(state)
        inner = [s for s in scr if s[2]]
        outer = [s for s in scr if not s[2]]
        if not outer or not scr:
            return []
        if not inner:           # desktop with two monitors: the first one leads
            inner, outer = [outer[0]], outer[1:]
        if mode == "mirror":
            sizes = None
            for s in scr:
                have = {(m[1], m[2]) for m in s[3]}
                sizes = have if sizes is None else sizes & have
            if not sizes:
                return []
            size = max(sizes, key=lambda wh: (wh[0] * wh[1], wh[0]))
            picks = [(s, cls._best(s[3], size)) for s in scr]
            scale = cls._scale(state, [m for _, m in picks], own=True)
            mons = [(s[0][0], m[0], {}) for s, m in picks]
            return [[(0, 0, scale, 0, True, mons)]]
        if mode == "builtin":
            use = inner[:1]
        elif mode == "external":
            use = outer
        else:
            use = inner[:1] + outer
        picks = [(s, cls._best(s[3])) for s in use]
        scale = cls._scale(state, [m for _, m in picks], own=mode == "external")
        out = []
        for divide in (True, False):
            x, lms = 0, []
            for i, (s, m) in enumerate(picks):
                lms.append((x, 0, scale, 0, i == 0, [(s[0][0], m[0], {})]))
                x += int(round(m[1] / scale)) if divide else m[1]
            if lms not in out:
                out.append(lms)
        return out

    @classmethod
    def apply(cls, mode):
        """Switch to mode. Returns None when done, else a short reason."""
        state = cls.state()
        if not state:
            return tr("Display settings are not available.")
        plans = cls.plans(state, mode)
        if not plans:
            return (tr("Connect a second screen first.") if len(cls.screens(state)) < 2
                    else tr("These screens have no size in common."))
        props = {}
        if "layout-mode" in state[3] and state[3].get("supports-changing-layout-mode"):
            props["layout-mode"] = GLib.Variant("u", state[3]["layout-mode"])
        err = None
        for lms in plans:
            arg = GLib.Variant("(uua(iiduba(ssa{sv}))a{sv})", (state[0], 0, lms, props))
            try:
                cls._call("ApplyMonitorsConfig", arg)          # 0 = verify only
            except GLib.Error as e:
                err = e.message
                continue
            try:
                cls._call("ApplyMonitorsConfig", GLib.Variant(
                    "(uua(iiduba(ssa{sv}))a{sv})", (state[0], 2, lms, props)))
                return None
            except GLib.Error as e:
                return e.message.split(":")[-1].strip() or tr("Couldn't change the displays.")
        return (err or "").split(":")[-1].strip() or tr("Couldn't change the displays.")

    @classmethod
    def watch(cls, callback):
        """callback() whenever a screen is plugged in, removed or changed."""
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            return bus.signal_subscribe(cls.NAME, cls.NAME, "MonitorsChanged", cls.PATH,
                                        None, Gio.DBusSignalFlags.NONE,
                                        lambda *a: callback())
        except GLib.Error:
            return 0


# ----------------------------------------------- Cinnamon hot-corner clash
class ScreenLock:
    """Tracks whether the Cinnamon lock screen / screensaver is up.

    While it is, the lock screen owns the pointer and keyboard: GlassDeck must
    not open (it would sit behind the lock screen without its grab)."""
    NAME = "org.cinnamon.ScreenSaver"
    PATH = "/org/cinnamon/ScreenSaver"

    def __init__(self, on_change=None):
        self.active = False
        self.on_change = on_change
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            self.bus = None
            return
        self.bus.signal_subscribe(self.NAME, self.NAME, "ActiveChanged", self.PATH,
                                  None, Gio.DBusSignalFlags.NONE, self._signal)
        self.bus.call(self.NAME, self.PATH, self.NAME, "GetActive", None,
                      GLib.VariantType.new("(b)"), Gio.DBusCallFlags.NO_AUTO_START, 1000,
                      None, self._got)

    def _set(self, active):
        active = bool(active)
        if active != self.active:
            self.active = active
            if self.on_change:
                self.on_change(active)

    def _got(self, bus, res):
        try:
            self._set(bus.call_finish(res).unpack()[0])
        except GLib.Error:
            pass

    def _signal(self, _bus, _sender, _path, _iface, _sig, params):
        self._set(params.unpack()[0])


class ColorFilter:
    """Colour filters, like the phone accessibility setting: Grayscale, and
    colour correction for the three kinds of colour blindness.

    Done in the compositor by a tiny Cinnamon extension shipped with GlassDeck:
    a shader on each window, panel and menu multiplies every pixel's RGB by a
    3x3 matrix. Nothing touches the gamma ramps, so the colour profile
    (colord / ICC calibration) and Night Light keep working exactly as before.
    GlassDeck computes the matrix and hands it to the extension through
    ~/.config/glassdeck/colorfilter, which also makes it stick across logins.

    Colour correction ("daltonize"): simulate how the screen looks with the
    deficiency (Machado, Oliveira & Fernandes 2009, full severity), take what
    gets lost, and move it into the channels the person still sees well. This
    does not restore colour vision; it makes colours that would look alike
    look different. The strength slider scales the correction.

    CRT monitor: no matrix. The extension draws it from the mode,
    the kind of CRT and the strength."""
    UUID = "grayscale@glassdeck"      # kept from 1.9: renaming would orphan installs
    SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cinnamon-extension", UUID)
    DEST = os.path.join(GLib.get_user_data_dir(), "cinnamon", "extensions", UUID)
    STATE = os.path.join(GLib.get_user_config_dir(), "glassdeck", "colorfilter")
    LEGACY = os.path.join(GLib.get_user_config_dir(), "glassdeck", "grayscale")
    _ext = GSetting("org.cinnamon", "enabled-extensions")
    available = _ext.available and os.path.isdir(SRC) and \
        "cinnamon" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()

    # (mode, title, subtitle)
    MODES = (
        ("grayscale", tr("Grayscale"), tr("Black and white")),
        ("deutan", tr("Red–Green"), tr("Deuteranomaly · most common")),
        ("protan", tr("Red–Green"), tr("Protanomaly · red weak")),
        ("tritan", tr("Blue–Yellow"), tr("Tritanomaly · blue weak")),
        ("crt", tr("CRT monitor"), tr("Scan lines, for retro games")),
    )
    # kinds of CRT; how each one looks is in the extension
    CRTS = (
        ("blend", tr("Console on a TV · blended pixels")),
        ("classic", tr("Standard tube")), ("arcade", tr("Arcade cabinet")),
        ("tv", tr("Living-room TV")), ("worn", tr("Worn-out TV")),
        ("pc", tr("PC monitor")), ("bw", tr("B&W TV")),
        ("green", tr("Green terminal")), ("amber", tr("Amber terminal")),
    )
    _LUMA = (0.2126, 0.7152, 0.0722)
    _SIM = {   # Machado 2009, severity 1.0
        "protan": ((0.152286, 1.052583, -0.204868),
                   (0.114503, 0.786281, 0.099216),
                   (-0.003882, -0.048116, 1.051998)),
        "deutan": ((0.367322, 0.860646, -0.227968),
                   (0.280085, 0.672501, 0.047413),
                   (-0.011820, 0.042940, 0.968881)),
        "tritan": ((1.255528, -0.076749, -0.178779),
                   (-0.078411, 0.930809, 0.147602),
                   (0.004733, 0.691367, 0.303900)),
    }
    # where the lost information goes: red-green loss -> green and blue,
    # blue-yellow loss -> red and green
    _SHIFT = {
        "protan": ((0, 0, 0), (0.7, 1, 0), (0.7, 0, 1)),
        "deutan": ((0, 0, 0), (0.7, 1, 0), (0.7, 0, 1)),
        "tritan": ((1, 0, 0.7), (0, 1, 0.7), (0, 0, 0)),
    }

    @classmethod
    def matrix(cls, mode, strength):
        """3x3 row-major matrix applied to (r, g, b)."""
        t = max(0.0, min(1.0, float(strength)))
        eye = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
        if mode == "grayscale":
            target = [list(cls._LUMA) for _ in range(3)]
        elif mode in cls._SIM:
            sim, shift = cls._SIM[mode], cls._SHIFT[mode]
            lost = [[eye[i][j] - sim[i][j] for j in range(3)] for i in range(3)]
            target = [[eye[i][j] + sum(shift[i][k] * lost[k][j] for k in range(3))
                       for j in range(3)] for i in range(3)]
        else:
            return eye
        return [[eye[i][j] + t * (target[i][j] - eye[i][j]) for j in range(3)] for i in range(3)]

    @classmethod
    def state(cls):
        """-> dict(on, mode, strength, crt, pixel)"""
        st = {"on": False, "mode": "grayscale", "strength": 1.0, "crt": "classic", "pixel": 0}
        try:
            with open(cls.STATE) as f:
                for line in f:
                    key, _, val = line.strip().partition("=")
                    if key == "on":
                        st["on"] = val == "1"
                    elif key == "mode" and val in [m[0] for m in cls.MODES]:
                        st["mode"] = val
                    elif key == "crt" and val in [c[0] for c in cls.CRTS]:
                        st["crt"] = val
                    elif key == "pixel":    # width of a game's pixel on the screen; 0: full screen
                        try:
                            val = float(val)
                            st["pixel"] = val if 1 <= val <= 40 else 0
                        except ValueError:
                            pass
                    elif key == "strength":
                        try:
                            st["strength"] = max(0.1, min(1.0, float(val)))
                        except ValueError:
                            pass
        except OSError:
            try:    # GlassDeck 1.9: grayscale only
                with open(cls.LEGACY) as f:
                    st["on"] = f.read().strip() == "1"
            except OSError:
                pass
        return st

    @classmethod
    def enabled(cls):
        return cls.state()["on"]

    @classmethod
    def title(cls, mode, crt=None):
        if mode == "crt" and crt:
            return "%s · %s" % (tr("CRT monitor"), dict(cls.CRTS)[crt])
        for m, title, sub in cls.MODES:
            if m == mode:
                return title if m in ("grayscale", "crt") else "%s · %s" % (title, sub.split(" ·")[0])
        return mode

    @classmethod
    def _install_extension(cls):
        """Copy (or update) the extension into ~/.local/share/cinnamon/extensions.
        -> True if any file changed."""
        os.makedirs(cls.DEST, exist_ok=True)
        changed = False
        for name in os.listdir(cls.SRC):
            src, dst = os.path.join(cls.SRC, name), os.path.join(cls.DEST, name)
            with open(src, "rb") as f:
                data = f.read()
            try:
                with open(dst, "rb") as f:
                    if f.read() == data:
                        continue
            except OSError:
                pass
            with open(dst, "wb") as f:
                f.write(data)
            changed = True
        return changed

    @classmethod
    def sync_extension(cls):
        """At start-up: after a GlassDeck upgrade, refresh an already-installed
        extension and make Cinnamon load the new code."""
        if not cls.available or not os.path.isdir(cls.DEST):
            return
        try:
            changed = cls._install_extension()
        except OSError:
            return
        current = cls._ext.get() or []
        if changed and cls.UUID in current:
            # Cinnamon reloads an extension when it leaves and re-enters the list
            cls._ext.set_strv([u for u in current if u != cls.UUID])
            GLib.timeout_add(800, lambda: (cls._enable_extension(), False)[1])

    @classmethod
    def _enable_extension(cls):
        current = cls._ext.get() or []
        if cls.UUID not in current:
            cls._ext.set_strv(list(current) + [cls.UUID])

    @classmethod
    def set(cls, on=None, mode=None, strength=None, crt=None, pixel=None):
        st = cls.state()
        if on is not None:
            st["on"] = bool(on)
        if mode is not None:
            st["mode"] = mode
        if crt is not None:
            st["crt"] = crt
        if pixel is not None:
            st["pixel"] = pixel
        if strength is not None:
            st["strength"] = max(0.1, min(1.0, float(strength)))
        if st["on"]:
            cls._install_extension()
        m = cls.matrix(st["mode"], st["strength"])
        os.makedirs(os.path.dirname(cls.STATE), exist_ok=True)
        tmp = cls.STATE + ".tmp"
        with open(tmp, "w") as f:
            f.write("on=%d\nmode=%s\ncrt=%s\npixel=%g\nstrength=%.2f\nmatrix=%s\n" % (
                st["on"], st["mode"], st["crt"], st["pixel"], st["strength"],
                " ".join("%.6f" % v for row in m for v in row)))
        os.replace(tmp, cls.STATE)
        try:
            os.remove(cls.LEGACY)
        except OSError:
            pass
        if st["on"]:
            cls._enable_extension()     # loads it; it reads the state file at once
        return st

    @classmethod
    def set_enabled(cls, on):
        cls.set(on=on)


Grayscale = ColorFilter     # name used by GlassDeck 1.9


class Blur:
    """Live blur behind the panel (Frosted material), done by the blur@glassdeck
    Cinnamon extension. GlassDeck only writes ~/.config/glassdeck/blur and makes
    sure the extension is installed and enabled."""
    UUID = "blur@glassdeck"
    SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cinnamon-extension", UUID)
    DEST = os.path.join(GLib.get_user_data_dir(), "cinnamon", "extensions", UUID)
    STATE = os.path.join(GLib.get_user_config_dir(), "glassdeck", "blur")
    _ext = GSetting("org.cinnamon", "enabled-extensions")
    available = _ext.available and os.path.isdir(SRC) and \
        "cinnamon" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    _last = None

    @classmethod
    def _install(cls):
        os.makedirs(cls.DEST, exist_ok=True)
        changed = False
        for name in os.listdir(cls.SRC):
            src, dst = os.path.join(cls.SRC, name), os.path.join(cls.DEST, name)
            with open(src, "rb") as f:
                data = f.read()
            try:
                with open(dst, "rb") as f:
                    if f.read() == data:
                        continue
            except OSError:
                pass
            with open(dst, "wb") as f:
                f.write(data)
            changed = True
        return changed

    @classmethod
    def set(cls, on, inset=22, radius=18, passes=6):
        """-> True if the blur is (being) provided."""
        if not cls.available:
            return False
        text = "on=%d\ninset=%d\nradius=%d\nblur=%d\n" % (bool(on), inset, radius, passes)
        if text == cls._last:
            return bool(on)
        cls._last = text
        try:
            changed = cls._install() if on else False
            os.makedirs(os.path.dirname(cls.STATE), exist_ok=True)
            tmp = cls.STATE + ".tmp"
            with open(tmp, "w") as f:
                f.write(text)
            os.replace(tmp, cls.STATE)
        except OSError:
            return False
        current = cls._ext.get() or []
        if on and cls.UUID not in current:
            cls._ext.set_strv(list(current) + [cls.UUID])
        elif on and changed:        # new code after an upgrade: re-enter the list to reload
            cls._ext.set_strv([u for u in current if u != cls.UUID])
            GLib.timeout_add(800, lambda: (cls._ext.set_strv(
                list(cls._ext.get() or []) + [cls.UUID]), False)[1])
        return bool(on)


class CinnamonHotCorner:
    """Cinnamon's own hot corners use org.cinnamon hotcorner-layout:
    ['action:enabled:delay', ...] for TL, TR, BL, BR."""
    _gs = GSetting("org.cinnamon", "hotcorner-layout")

    @classmethod
    def top_right_enabled(cls):
        layout = cls._gs.get() if cls._gs.available else None
        if not layout or len(layout) < 2:
            return False
        parts = layout[1].split(":")
        return len(parts) >= 2 and parts[1] == "true"

    @classmethod
    def disable_top_right(cls):
        layout = list(cls._gs.get() or [])
        if len(layout) >= 2:
            parts = layout[1].split(":")
            if len(parts) >= 2:
                parts[1] = "false"
                layout[1] = ":".join(parts)
                cls._gs.settings.set_strv(cls._gs.key, layout)


class Updates:
    """Asks GitHub, at most once a day, whether a newer GlassDeck release
    exists. The request carries no personal data (User-Agent "GlassDeck/x.y.z"),
    but GitHub does see the computer's IP address, so it can be switched off
    in Settings (config key "check_updates"). Nothing is downloaded or
    installed automatically."""
    REPO = "papersciencemind-maker/glassdeck"
    API = "https://api.github.com/repos/%s/releases/latest" % REPO
    PAGE = "https://github.com/%s/releases/latest" % REPO
    STATE = os.path.join(GLib.get_user_cache_dir(), "glassdeck", "update.json")
    INTERVAL = 24 * 3600        # between successful checks
    RETRY = 6 * 3600            # after a failed one (offline, rate limit…)

    @staticmethod
    def parse(version):
        """'v1.10.2' -> (1, 10, 2); None if it isn't a plain version."""
        parts = str(version or "").strip().lstrip("vV").split(".")
        try:
            return tuple(int(p) for p in parts)
        except ValueError:
            return None

    @classmethod
    def is_newer(cls, latest, current):
        a, b = cls.parse(latest), cls.parse(current)
        return a is not None and b is not None and a > b

    @classmethod
    def state(cls):
        try:
            with open(cls.STATE, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    @classmethod
    def _save(cls, data):
        try:
            os.makedirs(os.path.dirname(cls.STATE), exist_ok=True)
            tmp = cls.STATE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, cls.STATE)
        except OSError:
            pass

    @classmethod
    def fetch(cls, current):
        """-> {"version", "url", "deb"} of the latest release. Raises on error."""
        import urllib.request
        url = os.environ.get("GLASSDECK_UPDATE_URL") or cls.API   # override for testing
        req = urllib.request.Request(url, headers={
            "User-Agent": "GlassDeck/%s" % current,
            "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read(512 * 1024).decode("utf-8"))
        version = str(data.get("tag_name", "")).lstrip("vV")
        if cls.parse(version) is None:
            raise ValueError("no version in the release")
        asset = next((a for a in data.get("assets", [])
                      if str(a.get("name", "")).endswith("_all.deb")), {})
        digest = str(asset.get("digest") or "")
        return {"version": version, "url": data.get("html_url") or cls.PAGE,
                "deb": asset.get("browser_download_url"),
                "sha256": digest[7:] if digest.startswith("sha256:") else None}

    @classmethod
    def check(cls, current, force=False):
        """-> the latest release info if it is newer than `current`, else None.
        Uses the cached answer unless it is due (or force=True)."""
        st = cls.state()
        now = time.time()
        due = now - st.get("checked", 0) >= cls.INTERVAL and \
            now - st.get("tried", 0) >= cls.RETRY
        if force or due:
            st["tried"] = now
            try:
                st["latest"] = cls.fetch(current)
                st["checked"] = now
            except Exception:
                cls._save(st)
                if force:
                    raise
                latest = st.get("latest")
                return latest if latest and cls.is_newer(latest.get("version"), current) else None
            cls._save(st)
        latest = st.get("latest")
        if latest and cls.is_newer(latest.get("version"), current):
            return latest
        return None

    @classmethod
    def cached(cls, current):
        """The last answer, without asking GitHub (for start-up)."""
        latest = cls.state().get("latest")
        if latest and cls.is_newer(latest.get("version"), current):
            return latest
        return None

    @classmethod
    def dismiss(cls, version):
        """The X on the panel's update bar: hide it until the next version."""
        st = cls.state()
        st["dismissed"] = version
        cls._save(st)

    @classmethod
    def dismissed(cls, version):
        return cls.state().get("dismissed") == version

    @classmethod
    def install(cls, info, current):
        """Download the release's .deb, check it, and install it with
        `pkexec apt-get install` (Mint asks for the password in its own
        dialog). -> (ok, message). Runs in a thread."""
        import hashlib
        import urllib.request
        url = info.get("deb")
        if not url:
            return False, tr("This release has no .deb file.")
        folder = os.path.dirname(cls.STATE)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "glassdeck_%s_all.deb" % info["version"])
        req = urllib.request.Request(url, headers={"User-Agent": "GlassDeck/%s" % current})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read(32 * 1024 * 1024 + 1)
        except Exception:
            return False, tr("Couldn't download the update.")
        if len(data) > 32 * 1024 * 1024:
            return False, tr("The download is unexpectedly large.")
        if info.get("sha256") and hashlib.sha256(data).hexdigest() != info["sha256"]:
            return False, tr("The download is damaged (checksum mismatch).")
        with open(path, "wb") as f:
            f.write(data)
        # make sure it really is GlassDeck, and the version we expect
        rc, out = run(["dpkg-deb", "-f", path, "Package", "Version"])
        fields = dict(l.split(": ", 1) for l in out.splitlines() if ": " in l)
        if rc != 0 or fields.get("Package") != "glassdeck" or \
                fields.get("Version") != info["version"]:
            os.remove(path)
            return False, tr("The download isn't a GlassDeck %s package.") % info["version"]
        if not have("pkexec"):
            return False, tr("pkexec is missing: install %s by hand.") % path
        try:
            r = subprocess.run(["pkexec", "apt-get", "install", "-y", path],
                               capture_output=True, text=True, timeout=600)
            if r.returncode in (126, 127):
                return False, tr("Update cancelled.")
            if r.returncode != 0:
                last = (r.stderr or r.stdout or "").strip().splitlines()
                return False, tr("Install failed: ") + (last[-1][:120] if last else tr("unknown error"))
            return True, tr("GlassDeck %s installed.") % info["version"]
        except (OSError, subprocess.SubprocessError):
            return False, tr("Couldn't start the installer.")
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
