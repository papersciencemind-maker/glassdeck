"""GlassDeck configuration (~/.config/glassdeck/config.json)."""
import json
import os

from .i18n import CODES, tr

CONFIG_DIR = os.path.join(
    os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "glassdeck")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

# Materials. "glass" (Frosted: blurred backdrop) and "clear" (no panel background, only
# the tiles) are experimental and labelled so in Settings.
EXPERIMENTAL = os.environ.get("GLASSDECK_EXPERIMENTAL") == "1"
MODES = ("matte", "liquid", "glass", "clear")
# as Settings calls them: the same words in every app of the family
MODE_NAMES = {"matte": "Solid", "liquid": "Liquid Glass", "glass": "Frosted", "clear": "Clear"}
SLIDER_STYLES = ("thick", "thin")
APPEARANCES = ("auto", "dark", "light")
TRIGGERS = ("dwell", "hotcorner", "off")

# Edit Controls: movable modules (in this default order) …
SECTIONS = ("display", "sound", "microphone", "media", "actions")
# … and single controls that can be hidden
ITEMS = ("airplane", "focus", "dark_mode", "night_light",
         "keyboard", "caffeine", "grayscale", "displays", "screenshot", "lock", "battery", "signature")
LABELS = {
    "display": tr("Display"), "sound": tr("Sound"), "microphone": tr("Microphone"),
    "media": tr("Now Playing"), "actions": tr("Quick actions"),
    "airplane": tr("Airplane Mode"), "focus": tr("Focus"), "dark_mode": tr("Dark Mode"),
    "night_light": tr("Night Light"), "keyboard": tr("Keyboard Brightness"),
    "caffeine": tr("Keep Awake"), "grayscale": tr("Color Filters"), "displays": tr("Displays"), "screenshot": tr("Screenshot"), "lock": tr("Lock Screen"),
    "battery": tr("Battery"), "signature": tr("Love note"),
}

DEFAULTS = {
    # Visual material of the panel: matte (glass and clear are experimental)
    "mode": "matte",
    # auto follows the system colour scheme (org.x.apps.portal color-scheme)
    "appearance": "auto",
    "liquid": {},                # the settings of Liquid Glass (liquid.py): only what was changed
    "glass_in_dark": True,       # False: Frosted only in light mode, Solid when dark
    # hotcorner : open instantly when the pointer hits the top-right corner
    # dwell     : rest the pointer in the corner for `dwell_seconds` first
    # off       : only via tray icon / `glassdeck --toggle`
    "trigger": "hotcorner",
    "dwell_seconds": 2.0,
    "close_on_leave": True,      # the panel goes when the pointer leaves it; shortcuts then leave it open
    "corner_size": 4,            # px, size of the sensitive corner square
    "show_dwell_indicator": True,
    "ignore_fullscreen": True,   # corner does nothing over full-screen apps
    "show_tray_icon": True,
    "accent": "#0a84ff",         # macOS system blue
    "modules": list(SECTIONS),   # order of the movable modules
    "hidden": [],                # section / item ids that are switched off
    "slider_style": "thick",     # thick (macOS-like) or thin
    "text_scale": 100,           # panel text size in percent
    "text_follow_system": True,  # also grow / shrink with the system text-scaling factor
    "snip_pad_x": 64,            # editor: backdrop margin left and right
    "snip_pad_y": 64,            # editor: backdrop margin above and below
    "snip_ratio": "auto",        # editor: shape of the whole picture
    "snip_img_round": True,
    "snip_shadow": True,
    "snip_shadow_size": 10,
    "snip_shadow_alpha": 35,     # percent
    "snip_img_radius": 16,       # editor: corners of the picture
    "snip_bg_radius": 0,         # editor: corners of the backdrop
    "snip_bg": "sunset",         # editor: backdrop (a preset, plain colour, "image" or "none")
    "snip_bg_color": "#2f6fed",
    "snip_bg_image": "",
    "snip_bg_folders": [],       # editor: picture folders offered as backdrops
    "snip_text": {},             # the text on screenshots as last used: font, size, bold ...
    "snip_round": False,         # screenshots from the editor get squircle corners
    "save_folder": "",           # where screenshots are saved; empty = the Pictures folder
    "snip_editor": True,         # area screenshots open the editor (draw, copy, save, pin)
    "language": "auto",          # auto = the system language, or en / vi / zh / ja / ko
    "check_updates": True,       # ask GitHub once a day for a newer release
    "config_version": 2,
}


class Config:
    def __init__(self):
        self.data = dict(DEFAULTS)
        self._listeners = []
        self.load()

    def load(self):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as fh:
                stored = json.load(fh)
            self.data["config_version"] = 1     # files written before v2 lack it
            for key, value in stored.items():
                if key in DEFAULTS:
                    self.data[key] = value
        except (OSError, ValueError):
            pass
        self._sanitize()

    def _sanitize(self):
        d = self.data
        if d["mode"] == "mate":          # accept the alternative spelling
            d["mode"] = "matte"
        if d["mode"] == "translucent":   # removed in v2
            d["mode"] = "matte"
        if d.get("config_version", 1) < 2:
            # v2: the corner opens instantly by default
            d["trigger"] = "hotcorner"
            d["config_version"] = 2
        if not isinstance(d.get("save_folder"), str):
            d["save_folder"] = ""
        order = [m for m in d.get("modules") or [] if m in SECTIONS]
        order = list(dict.fromkeys(order))                  # drop duplicates
        d["modules"] = order + [m for m in SECTIONS if m not in order]
        d["hidden"] = [h for h in dict.fromkeys(d.get("hidden") or [])
                       if h in SECTIONS or h in ITEMS]
        if d.get("mode") == "transparent":      # renamed
            d["mode"] = "glass"
        if d.get("language") not in CODES:
            d["language"] = DEFAULTS["language"]
        try:
            d["text_scale"] = max(70, min(150, int(d.get("text_scale", 100))))
        except (TypeError, ValueError):
            d["text_scale"] = 100
        if not isinstance(d.get("snip_text"), dict):
            d["snip_text"] = {}
        folders = d.get("snip_bg_folders")
        d["snip_bg_folders"] = [f for f in folders if isinstance(f, str)] if isinstance(folders, list) else []
        d["text_follow_system"] = bool(d.get("text_follow_system", True))
        if d.get("slider_style") not in SLIDER_STYLES:
            d["slider_style"] = DEFAULTS["slider_style"]
        if d["mode"] not in MODES:
            d["mode"] = DEFAULTS["mode"]
        if not isinstance(d.get("liquid"), dict):
            d["liquid"] = {}
        d["glass_in_dark"] = bool(d.get("glass_in_dark", True))
        if d["appearance"] not in APPEARANCES:
            d["appearance"] = DEFAULTS["appearance"]
        if d["trigger"] not in TRIGGERS:
            d["trigger"] = DEFAULTS["trigger"]
        try:
            d["dwell_seconds"] = min(10.0, max(0.2, float(d["dwell_seconds"])))
        except (TypeError, ValueError):
            d["dwell_seconds"] = DEFAULTS["dwell_seconds"]
        try:
            d["corner_size"] = min(64, max(1, int(d["corner_size"])))
        except (TypeError, ValueError):
            d["corner_size"] = DEFAULTS["corner_size"]

    def save(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, indent=2)
        os.replace(tmp, CONFIG_PATH)

    def __getitem__(self, key):
        return self.data[key]

    def set(self, key, value):
        if self.data.get(key) == value:
            return
        self.data[key] = value
        self._sanitize()
        self.save()
        for cb in list(self._listeners):
            cb(key, self.data[key])

    def connect(self, callback):
        self._listeners.append(callback)
