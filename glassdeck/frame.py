"""FrameDeck's screen frame (MacMint's Frame theme): while it is on, the panel is a
tab of that frame in the top right corner, in the frame's colours and corner shape."""
import json
import math
import os
import time

from gi.repository import Gio, GLib


_seen = (0.0, None)


def look():
    """-> dict(dark, surface, soft, radius, squircle), or None when there is no frame.
    Asked at every repaint, so the files are read at most every half second."""
    global _seen
    if time.monotonic() - _seen[0] > 0.5:
        _seen = (time.monotonic(), _read())
    return _seen[1]


def _read():
    source = Gio.SettingsSchemaSource.get_default()
    if not source.lookup("org.cinnamon", True):
        return None
    if "framedeck@macmint" not in Gio.Settings.new("org.cinnamon").get_strv("enabled-extensions"):
        return None
    conf = GLib.get_user_config_dir()
    try:
        with open(os.path.join(conf, "framedeck", "palette.json")) as f:
            palette = json.load(f)
        out = {name: tuple(int(palette[name][i:i + 2], 16) / 255 for i in (1, 3, 5)) for name in ("surface", "soft")}
        out["dark"] = palette["mode"] == "dark"
    except (OSError, ValueError, KeyError, TypeError):
        return None
    try:
        with open(os.path.join(conf, "macmint", "config.json")) as f:
            mine = json.load(f)
        out["radius"] = max(0.0, min(25.0, float(mine.get("corner_radius", 20))))
        out["squircle"] = mine.get("squircle", True) is not False
    except (OSError, ValueError, TypeError, AttributeError):
        out["radius"], out["squircle"] = 20.0, True
    return out


def draw(cr, frame, x, y, wd, ht, margin):
    """The tab: flush with the bar above and the frame's right side, flaring into both."""
    reach = frame["radius"] * (1.5 if frame["squircle"] else 1.0)
    power = 2 / 3 if frame["squircle"] else 1.0
    q = [(max(0.0, math.cos(math.pi / 2 * i / 16)) ** power,
          max(0.0, math.sin(math.pi / 2 * i / 16)) ** power) for i in range(17)]
    flare = min(reach, margin)                  # the window has no more room than its margin
    r = min(reach, wd / 2, ht / 2)
    right, bottom = x + wd, y + ht

    def outline():                              # the side that faces the desktop
        for c, s in q:                          # out of the bar
            cr.line_to(x - flare + flare * s, y + flare - flare * c)
        for c, s in q:                          # the free corner
            cr.line_to(x + r - r * c, bottom - r + r * s)
        for c, s in q:                          # into the right side
            cr.line_to(right - flare + flare * s, bottom + flare - flare * c)

    cr.new_path()
    cr.move_to(x - flare, y)
    outline()
    cr.line_to(right, y)
    cr.close_path()
    cr.set_source_rgb(*frame["surface"])
    cr.fill()
    cr.new_path()
    cr.move_to(x - flare, y)
    outline()
    cr.set_source_rgb(*frame["soft"])
    cr.set_line_width(1)
    cr.stroke()
