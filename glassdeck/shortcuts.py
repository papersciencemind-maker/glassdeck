"""Keyboard shortcuts for GlassDeck actions.

They are stored as ordinary Cinnamon custom shortcuts (System Settings ›
Keyboard › Shortcuts › Custom Shortcuts), each running a `glassdeck …`
command, so they work whether the panel is open or not and can also be edited
or removed there. Nothing is bound until the user chooses to."""
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from .i18n import tr

BASE = "org.cinnamon.desktop.keybindings"
CUSTOM = BASE + ".custom-keybinding"
PATH = "/org/cinnamon/desktop/keybindings/custom-keybindings/"
# schemas whose shortcuts a new one must not collide with
OTHERS = (BASE, BASE + ".wm", BASE + ".media-keys", "org.cinnamon.muffin.keybindings",
          "org.cinnamon.muffin.wayland.keybindings")

# (id, group, title, glassdeck arguments, suggested shortcut)
ACTIONS = (
    ("panel", "GlassDeck", tr("Open / close the panel"), "--toggle", "<Super><Shift>a"),
    ("displays", "GlassDeck", tr("Displays (projector…)"), "--page display", "<Super><Shift>p"),
    ("filter", tr("Screen colors"), tr("Color filter on / off"), "--grayscale", "<Super><Alt>c"),
    ("grayscale", tr("Screen colors"), tr("Grayscale"), "--filter grayscale", "<Super><Alt>g"),
    ("deutan", tr("Screen colors"), tr("Red–Green (deuteranomaly)"), "--filter deutan", "<Super><Alt>d"),
    ("protan", tr("Screen colors"), tr("Red–Green (protanomaly)"), "--filter protan", "<Super><Alt>r"),
    ("tritan", tr("Screen colors"), tr("Blue–Yellow (tritanomaly)"), "--filter tritan", "<Super><Alt>b"),
    ("crt", tr("Screen colors"), tr("CRT monitor"), "--filter crt", "<Super><Alt>t"),
    ("night", tr("Screen colors"), tr("Night Light"), "--do night", "<Super><Alt>n"),
    ("dark", tr("Screen colors"), tr("Dark Mode"), "--do dark", "<Super><Alt>m"),
    ("snip", tr("Screenshots"), tr("Screenshot with editor"), "--snip", "<Super><Alt>s"),
    ("focus", tr("System"), tr("Focus (do not disturb)"), "--do focus", "<Super><Alt>f"),
    ("awake", tr("System"), tr("Keep Awake"), "--do awake", "<Super><Alt>k"),
)

MODS = (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK |
        Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.SUPER_MASK)


def _norm(mods):
    if mods & Gdk.ModifierType.MOD4_MASK:       # X reports Super as Mod4
        mods |= Gdk.ModifierType.SUPER_MASK
    return int(mods & MODS)


def parse(accel):
    """-> (keyval, modifiers) comparable with key_of(), or None."""
    key, mods = Gtk.accelerator_parse(accel or "")
    return (Gdk.keyval_to_lower(key), _norm(mods)) if key else None


def key_of(event):
    """The pressed combination, with the key as it is without Shift."""
    keymap = Gdk.Keymap.get_for_display(Gdk.Display.get_default())
    ok, keyval = keymap.translate_keyboard_state(
        event.hardware_keycode, Gdk.ModifierType(0), event.group)[:2]
    if not ok:
        keyval = event.keyval
    if keyval == Gdk.KEY_Sys_Req:
        keyval = Gdk.KEY_Print
    return Gdk.keyval_to_lower(keyval), _norm(event.state)


def label(accel):
    p = parse(accel)
    if not p:
        return tr("Not set")
    return Gtk.accelerator_get_label(p[0], Gdk.ModifierType(p[1]))


def accel_from_event(event):
    """Accelerator string for a key press while choosing a shortcut.
    None: only modifiers so far. "": not usable as a global shortcut."""
    if Gdk.keyval_name(event.keyval).split("_")[0] in (
            "Control", "Shift", "Alt", "Super", "Meta", "Hyper", "ISO", "Caps", "Num"):
        return None
    keyval, mods = key_of(event)
    alone_ok = (Gdk.KEY_F1 <= keyval <= Gdk.KEY_F12 or keyval == Gdk.KEY_Print
                or Gdk.keyval_name(keyval).startswith("XF86"))
    if not alone_ok and not mods & ~int(Gdk.ModifierType.SHIFT_MASK):
        return ""                               # it would swallow normal typing
    return Gtk.accelerator_name(keyval, Gdk.ModifierType(mods))


def _schema(name):
    src = Gio.SettingsSchemaSource.get_default()
    return src.lookup(name, True) if src is not None else None


def available():
    return _schema(BASE) is not None and _schema(CUSTOM) is not None


def _entry(ident):
    return Gio.Settings.new_with_path(CUSTOM, PATH + ident + "/")


def _ids():
    return [i for i in Gio.Settings.new(BASE).get_strv("custom-list") if i != "__dummy__"]


def _action_of(command):
    """Which ACTIONS id a custom shortcut's command is, or None."""
    words = command.split()
    if not words or words[0].rsplit("/", 1)[-1] != "glassdeck":
        return None
    args = " ".join(words[1:])
    return next((a[0] for a in ACTIONS if a[3] == args), None)


def current():
    """-> {action id: accelerator} for the shortcuts that are set."""
    out = {}
    if not available():
        return out
    for ident in _ids():
        e = _entry(ident)
        action = _action_of(e.get_string("command"))
        binding = [b for b in e.get_strv("binding") if b]
        if action and binding:
            out[action] = binding[0]
    return out


def conflict(accel, action):
    """Name of whatever already uses accel, or None."""
    want = parse(accel)
    for ident, other in current().items():
        if ident != action and parse(other) == want:
            return next(a[2] for a in ACTIONS if a[0] == ident)
    for name in OTHERS:
        schema = _schema(name)
        if schema is None:
            continue
        s = Gio.Settings.new(name)
        for key in schema.list_keys():
            if key == "custom-list" or schema.get_key(key).get_value_type().dup_string() != "as":
                continue
            if any(parse(a) == want for a in s.get_strv(key)):
                return key.replace("-", " ")
    for ident in _ids():
        e = _entry(ident)
        if (_action_of(e.get_string("command")) is None
                and any(parse(a) == want for a in e.get_strv("binding"))):
            return e.get_string("name") or tr("a custom shortcut")
    return None


def foreign():
    """[(accelerator, command)] of the user's own custom shortcuts that are not
    GlassDeck's (Flameshot, a script...)."""
    out = []
    if not available():
        return out
    for ident in _ids():
        e = _entry(ident)
        cmd = e.get_string("command")
        if _action_of(cmd) is None and cmd.strip():
            out += [(a, cmd) for a in e.get_strv("binding") if a]
    return out


def _publish(ids):
    """Write custom-list so that Cinnamon reloads it: the list has to change,
    which its own settings window does by adding or removing "__dummy__"."""
    base = Gio.Settings.new(BASE)
    had = "__dummy__" in base.get_strv("custom-list")
    base.set_strv("custom-list", ids if had else ids + ["__dummy__"])
    Gio.Settings.sync()


def assign(action, accel):
    """Set (or with None remove) the shortcut of an action."""
    if not available():
        return
    ids = _ids()
    mine = [i for i in ids if _action_of(_entry(i).get_string("command")) == action]
    if not accel:
        for ident in mine:
            e = _entry(ident)
            for key in ("name", "command", "binding"):
                e.reset(key)
            ids.remove(ident)
        _publish(ids)
        return
    if mine:
        ident = mine[0]
    else:
        n = 0
        while "custom%d" % n in ids:
            n += 1
        ident = "custom%d" % n
        ids.append(ident)
    spec = next(a for a in ACTIONS if a[0] == action)
    e = _entry(ident)
    e.set_string("name", "GlassDeck: " + spec[2])
    e.set_string("command", "glassdeck " + spec[3])
    e.set_strv("binding", [accel])
    _publish(ids)


def assign_suggested():
    """Give every unset action its suggested shortcut, unless it is taken.
    -> titles that were skipped."""
    skipped = []
    have = current()
    for ident, _group, title, _args, accel in ACTIONS:
        if ident in have:
            continue
        if conflict(accel, ident):
            skipped.append(title)
        else:
            assign(ident, accel)
    return skipped


def remove_all():
    for ident in list(current()):
        assign(ident, None)


def action_for(event):
    """The GlassDeck action bound to this key press, if any."""
    want = key_of(event)
    return next((a for a, accel in current().items() if parse(accel) == want), None)
