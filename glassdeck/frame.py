"""FrameDeck's screen frame (MacMint's Frame theme): while it is on, the panel is a
tab of that frame in the top right corner, in the frame's colours and corner shape."""
import json
import math
import os
import time

from gi.repository import Gio, GLib


_seen = (0.0, None)


def _run(name):
    return os.path.join(GLib.get_user_runtime_dir(), "framedeck", name)


def casts():
    """What FrameDeck says when it casts the shadow of every tab itself (it has the frame's, so
    the two join): {"zone": [x, y, width, height] that opens its dashboard}, or None."""
    try:
        with open(_run("casts")) as f:
            out = json.load(f)
        return out if isinstance(out, dict) else None
    except (OSError, ValueError):
        return None


def report(name, x, y, width, height, sides):
    """Say where our tab is (screen pixels), for FrameDeck to cast its shadow."""
    text = json.dumps({"x": x, "y": y, "width": width, "height": height, "sides": sides, "pid": os.getpid()})
    try:
        os.makedirs(os.path.dirname(_run(name)), mode=0o700, exist_ok=True)
        with open(_run(name + ".new"), "w") as f:
            f.write(text)
        os.replace(_run(name + ".new"), _run(name + ".tab"))
    except OSError:
        pass


def retract(name):
    try:
        os.remove(_run(name + ".tab"))
    except OSError:
        pass


def wanted_elsewhere(px, py, bottom):
    """The pointer (screen pixels) is where FrameDeck's dashboard or the dock comes out.
    `bottom` is the screen's last row."""
    said = casts()
    if said is None:
        return False
    boxes = [said.get("zone")]
    try:
        with open(_run("wavedock.tab")) as f:
            dock = json.load(f)
        boxes.append([dock["x"], dock["y"], dock["width"], dock["height"] + 16])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    for box in boxes:
        if box and box[0] <= px <= box[0] + box[2] and box[1] <= py <= box[1] + box[3]:
            return True
    return py >= bottom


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
        out = {name: tuple(int(palette[name][i:i + 2], 16) / 255 for i in (1, 3, 5)) for name in ("surface", "soft", "accent")}
        out["accent_hex"] = palette["accent"]
        out["dark"] = palette["mode"] == "dark"
    except (OSError, ValueError, KeyError, TypeError):
        return None
    try:
        with open(os.path.join(conf, "macmint", "config.json")) as f:
            mine = json.load(f)
        out["radius"] = max(0.0, min(25.0, float(mine.get("corner_radius", 20))))
        out["squircle"] = mine.get("squircle", True) is not False
        out["shadow"] = max(0.0, min(100.0, float(mine.get("frame_shadow", 45))))
    except (OSError, ValueError, TypeError, AttributeError):
        out["radius"], out["squircle"], out["shadow"] = 20.0, True, 45.0
    return out


def draw(cr, frame, x, y, wd, ht, margin):
    """The tab: flush with the bar above and the frame's right side, flaring into both."""
    reach = frame["radius"] * (1.5 if frame["squircle"] else 1.0)
    power = 2 / 3 if frame["squircle"] else 1.0
    q = [(max(0.0, math.cos(math.pi / 2 * i / 16)) ** power,
          max(0.0, math.sin(math.pi / 2 * i / 16)) ** power) for i in range(17)]
    flare = min(reach, margin, ht)              # the window has no more room than its margin
    r = min(reach, wd / 2, ht / 2)
    right, bottom = x + wd, y + ht

    def outline():                              # the side that faces the desktop
        for c, s in q:                          # out of the bar
            cr.line_to(x - flare + flare * s, y + flare - flare * c)
        for c, s in q:                          # the free corner
            cr.line_to(x + r - r * c, bottom - r + r * s)
        for c, s in q:                          # into the right side
            cr.line_to(right - flare + flare * s, bottom + flare - flare * c)

    reach_out = 0 if casts() else min(margin, 14)    # an older FrameDeck: the shadow is ours to draw
    for i in range(int(reach_out), 0, -1):
        cr.new_path()
        cr.move_to(x - flare, y)
        outline()
        cr.set_source_rgba(0, 0, 0, frame.get("shadow", 0) / 100 * 0.5 / reach_out * (1 - (i - 1) / reach_out))
        cr.set_line_width(2 * i)
        cr.stroke()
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
