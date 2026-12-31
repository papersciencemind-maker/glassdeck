"""Dynamic stylesheet: one CSS per (mode, appearance) combination."""
import re


# On the pages of the settings the glass is frosted: at least this much of these (liquid.MIST), and "frost" painted over it
FROST = {"blur": 100, "strength": 80}
# Panel tint per material.  ("transparent" is shelved, kept for experimental use.)  (r, g, b, a) in 0..1, drawn with cairo.
PALETTE = {
    "dark": {
        "glass":       {"tint": (0.10, 0.10, 0.11, 0.16), "frost": (0.10, 0.10, 0.11, 0.56), "tile": "rgba(60,60,64,0.50)",
                        "tile_hover": "rgba(78,78,82,0.60)", "border": (1, 1, 1, 0.22)},
        "liquid":      {"tint": (0, 0, 0, 0), "frost": (0.10, 0.10, 0.11, 0.56), "tile": "rgba(255,255,255,0.10)",
                        "tile_hover": "rgba(255,255,255,0.17)", "border": (1, 1, 1, 0.22)},
        # no panel background at all: only the tiles stay (opaque, like matte)
        "clear":       {"tint": (0, 0, 0, 0), "tile": "#3a3a3c",
                        "tile_hover": "#444446", "border": (0, 0, 0, 0)},
        "matte":       {"tint": (0.157, 0.157, 0.165, 1.0), "tile": "#3a3a3c",
                        "tile_hover": "#444446", "border": (1, 1, 1, 0.10)},
        "fg": "#f5f5f7", "fg_dim": "rgba(245,245,247,0.60)",
        "off_circle": "rgba(255,255,255,0.16)", "off_icon": "#f5f5f7",
        "track": "rgba(255,255,255,0.16)", "fill": "#ffffff", "fill_icon": "#3a3a3c",
        "sep": "rgba(255,255,255,0.10)",
    },
    "light": {
        "glass":       {"tint": (1, 1, 1, 0.18), "frost": (0.96, 0.96, 0.97, 0.60), "tile": "rgba(255,255,255,0.66)",
                        "tile_hover": "rgba(255,255,255,0.78)", "border": (1, 1, 1, 0.55)},
        "liquid":      {"tint": (0, 0, 0, 0), "frost": (0.96, 0.96, 0.97, 0.60), "tile": "rgba(255,255,255,0.36)",
                        "tile_hover": "rgba(255,255,255,0.54)", "border": (1, 1, 1, 0.55)},
        "clear":       {"tint": (0, 0, 0, 0), "tile": "#ffffff",
                        "tile_hover": "#f4f4f6", "border": (0, 0, 0, 0)},
        "matte":       {"tint": (0.925, 0.925, 0.93, 1.0), "tile": "#ffffff",
                        "tile_hover": "#f4f4f6", "border": (0, 0, 0, 0.10)},
        "fg": "#1d1d1f", "fg_dim": "rgba(29,29,31,0.58)",
        "off_circle": "rgba(0,0,0,0.09)", "off_icon": "#1d1d1f",
        "track": "rgba(0,0,0,0.10)", "fill": "accent", "fill_icon": "#ffffff",
        "sep": "rgba(0,0,0,0.08)",
    },
}


def colors(mode, appearance):
    p = PALETTE[appearance]
    if mode == "liquid":        # the quieter words stand on a moving picture: firmer than on a plain panel
        p = dict(p, fg_dim="rgba(245,245,247,0.80)" if appearance == "dark" else "rgba(29,29,31,0.74)")
    return p, p[mode]


def _font_family():
    """The system UI font first (so MacMint's Fonts page applies here too), then the old fallbacks."""
    fam = ""
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk, Pango
        name = Gtk.Settings.get_default().props.gtk_font_name or ""
        fam = Pango.FontDescription.from_string(name).get_family() or ""
    except Exception:
        pass
    fam = fam.split(",")[0].strip().replace('"', "")
    lead = ['"%s"' % fam] if fam and fam.lower() not in ("sans", "sans-serif") else []
    return ", ".join(lead + ['"SF Pro Text"', '"Inter"', '"Ubuntu"', "sans-serif"])


def build_css(mode, appearance, accent, text=1.0, accent_sliders=False):
    css = _build_css(mode, appearance, accent, accent_sliders)
    if abs(text - 1.0) > 0.004:
        css = re.sub(r"(font-size:\s*)(\d+(?:\.\d+)?)(pt|px)",
                     lambda m: "%s%.2f%s" % (m.group(1), float(m.group(2)) * text, m.group(3)), css)
    return css


def _build_css(mode, appearance, accent, accent_sliders=False):
    p, m = colors(mode, appearance)
    # In the see-through material a soft shadow keeps text readable on any wallpaper.
    if mode in ("glass", "liquid"):
        shadow = ("0 1px 2px rgba(0,0,0,0.45)" if appearance == "dark"
                  else "0 1px 2px rgba(255,255,255,0.75)")
        text_shadow = "text-shadow: %s; -gtk-icon-shadow: %s;" % (shadow, shadow)
    else:
        text_shadow = "text-shadow: none; -gtk-icon-shadow: none;"
    slider_track = p["track"]
    if mode in ("matte", "clear"):
        slider_track = "rgba(255,255,255,0.10)" if appearance == "dark" else "#e1e1e6"
    # white tiles: a white slider fill would vanish, so light mode fills with the accent
    fill = accent if p["fill"] == "accent" or accent_sliders else p["fill"]
    # Clear: text sitting straight on the desktop (no tile behind it) is black
    # with a white halo, so it reads on any wallpaper
    halo = "0 0 1px #fff, 0 0 2px #fff, 0 0 3px #fff, 0 0 4px #fff, 0 0 6px #fff, 0 0 10px rgba(255,255,255,0.95)"
    clear_extra = """
.glassdeck .bare label, .glassdeck .bare image, .glassdeck label.bare {
    color: #000000; text-shadow: %s; -gtk-icon-shadow: %s; font-weight: 600; opacity: 1;
}
""" % (halo, halo) if mode == "clear" else ""
    if mode in ("glass", "liquid"):     # text straight on the glass (footer): full strength, not dimmed
        clear_extra = ".glassdeck .bare label { color: %s; font-weight: 500; }\n" % p["fg"]
    light_extra = """
.glassdeck scale slider { box-shadow: 0 0 0 0.5px rgba(0,0,0,0.22), 0 1px 4px rgba(0,0,0,0.38); }
""" if appearance == "light" else ""

    return """
window.glassdeck, window.glassdeck-indicator { background: transparent; }
.glassdeck * { color: %(fg)s; font-family: %(ff)s; %(ts)s }
.glassdeck label { font-size: 11pt; }
.glassdeck .title { font-weight: 600; font-size: 11pt; }
.glassdeck .subtitle { color: %(dim)s; font-size: 9.5pt; }
.glassdeck .small-caption { font-size: 9.5pt; font-weight: 600; }
.glassdeck .heading { font-weight: 700; font-size: 12.5pt; }
.glassdeck .section { color: %(dim)s; font-weight: 600; font-size: 9.5pt; }

/* tiles are painted by widgets._draw_tile (a squircle, which CSS cannot do):
   the colours below stay transparent, the sizes still come from here */
/* footer (battery, Edit GlassDeck...): same size as the connectivity names */
.glassdeck .bare label.subtitle { font-size: 9.5pt; font-weight: 600; }
/* the narrow connectivity tile keeps a slightly smaller size so names fit */
.glassdeck .conn-row .title { font-size: 9.5pt; }
.glassdeck .conn-row .subtitle { font-size: 8.5pt; }
.glassdeck .conn-row button { padding: 0 2px; }
.glassdeck .small-tile { padding: 10px 4px; }
.glassdeck .tile.action-tile { padding: 4px 0; }
/* tiles are custom-painted: keep every theme state (focus, pressed...) from adding its own box */
.glassdeck button.tile, .glassdeck button.tile:hover, .glassdeck button.tile:active,
.glassdeck button.tile:focus, .glassdeck button.tile:checked, .glassdeck button.tile:backdrop {
    background-image: none; box-shadow: none; outline-style: none; text-shadow: none;
}
/* language picker (a combo box) */
.glassdeck combobox button {
    background-image: none; background-color: alpha(%(fg)s, 0.08); border: none; box-shadow: none;
    border-radius: 9px; padding: 4px 10px; min-height: 0;
}
.glassdeck combobox button:hover { background-color: alpha(%(fg)s, 0.14); }
.glassdeck combobox button, .glassdeck combobox button * { font-size: 10pt; }
.glassdeck combobox arrow { min-width: 0; background: none; border: none; box-shadow: none; }
.glassdeck .tile {
    background: none; background-color: transparent;
    border-radius: 16px; border: 1px solid transparent;
    padding: 10px;
}
.glassdeck .tile.scrolled { padding-right: 2px; }
.glassdeck button.tile:hover, .glassdeck button.tile:active,
.glassdeck .tile.on { background: none; background-color: transparent; }
.glassdeck .tile.on * { color: #ffffff; }

.glassdeck button {
    background: none; border: none; box-shadow: none; outline: none;
    padding: 0; min-height: 0; min-width: 0; border-radius: 10px;
}
.glassdeck button.flat-row { padding: 6px 8px; border-radius: 8px; }
.glassdeck button.flat-row:hover { background-color: alpha(%(fg)s, 0.08); }

.glassdeck .circle {
    background-color: %(off_circle)s; border-radius: 999px;
    min-width: 30px; min-height: 30px; padding: 0;
    transition: background-color 150ms ease;
}
.glassdeck .circle image { color: %(off_icon)s; }
.glassdeck button.circle:hover { background-color: alpha(%(fg)s, 0.24); }
.glassdeck .circle.on { background-color: %(accent)s; }
.glassdeck .circle.on image { color: #ffffff; -gtk-icon-shadow: none; }
.glassdeck .circle.big { min-width: 34px; min-height: 34px; }

.glassdeck button.icon-btn { padding: 4px; border-radius: 999px; }
.glassdeck button:disabled { opacity: 0.3; }
.glassdeck button.icon-btn:hover { background-color: alpha(%(fg)s, 0.10); }
.glassdeck button.np-close { padding: 3px; margin: -6px -6px 0 -2px; opacity: 0.55; }
.glassdeck button.np-close:hover { opacity: 1; }

/* macOS-style thick slider */
.glassdeck scale { padding: 0; margin: 0; }
/* GTK moves the knob's centre from end to end of the trough's content box:
   12px padding keeps the whole knob inside the rounded track, and the fill
   reaches back out to the track's ends under the knob */
.glassdeck scale trough {
    min-height: 24px; border-radius: 12px; border: none; padding: 0 12px;
    background-color: %(track)s; box-shadow: none;
}
.glassdeck scale highlight {
    min-height: 24px; border-radius: 12px; background-color: %(fill)s; border: none;
    margin: 0 -12px;
}
.glassdeck scale slider {
    min-width: 24px; min-height: 24px; margin: 0; border-radius: 12px;
    background-color: #ffffff; border: none;
    box-shadow: 0 0 0 0.5px rgba(0,0,0,0.12), 0 1px 3px rgba(0,0,0,0.30);
}
.glassdeck scale.small-scale trough, .glassdeck scale.small-scale highlight {
    min-height: 6px; border-radius: 3px;
}
.glassdeck scale.small-scale trough { padding: 0 9px; }
.glassdeck scale.small-scale highlight { margin: 0 -9px; }
.glassdeck scale.small-scale highlight { background-color: %(accent)s; }
.glassdeck scale.small-scale slider { min-width: 18px; min-height: 18px; margin: -6px 0; }
.glassdeck .slider-icon { color: %(fill_icon)s; -gtk-icon-shadow: none; }
.glassdeck .icon-on-track .slider-icon { color: %(dim)s; }

.glassdeck switch {
    background-color: alpha(%(fg)s, 0.18); border: none; border-radius: 999px;
    min-height: 20px; min-width: 36px; box-shadow: none;
}
.glassdeck switch image { color: transparent; -gtk-icon-shadow: none; }
/* clean switches whatever the GTK theme draws on them (tick marks, I/O labels, gradients) */
.glassdeck switch, .glassdeck switch:checked, .glassdeck switch:hover, .glassdeck switch:active,
.glassdeck switch:focus, .glassdeck switch:disabled { background-image: none; outline-style: none; }
.glassdeck switch label, .glassdeck switch:checked label { opacity: 0; font-size: 0; min-width: 0; min-height: 0; margin: 0; padding: 0; }
.glassdeck switch slider, .glassdeck switch:checked slider, .glassdeck switch:hover slider,
.glassdeck switch:active slider, .glassdeck switch:focus slider, .glassdeck switch:disabled slider {
    background-image: none; -gtk-icon-source: none; border-image: none; outline-style: none;
}
.glassdeck switch:checked { background-color: %(accent)s; }
.glassdeck label.accent { color: %(accent)s; font-weight: bold; }
.glassdeck label.signature {
    font-family: "Dancing Script", "Caveat", "Z003", cursive;
    font-style: italic; font-size: 17px; margin-top: -4px; opacity: 0.75;
}
.glassdeck switch slider {
    background-color: #ffffff; border: none; border-radius: 999px;
    min-width: 18px; min-height: 18px; margin: 1px; box-shadow: 0 1px 2px rgba(0,0,0,0.3);
}

.glassdeck .segmented {
    background-color: alpha(%(fg)s, 0.08); border-radius: 9px; padding: 2px;
}
.glassdeck .segmented button { padding: 5px 8px; border-radius: 7px; }
.glassdeck .segmented button label { font-size: 10pt; }
.glassdeck .segmented button:checked { background-color: %(accent)s; }
.glassdeck .segmented button:checked label { color: #ffffff; font-weight: 600; }

.glassdeck entry {
    background-color: alpha(%(fg)s, 0.08); color: %(fg)s; caret-color: %(fg)s;
    border: 1px solid alpha(%(fg)s, 0.15); border-radius: 7px; padding: 4px 8px;
    box-shadow: none;
}
.glassdeck entry:focus { border-color: %(accent)s; }
.glassdeck button.pill {
    background-color: %(accent)s; border-radius: 7px; padding: 4px 12px;
}
.glassdeck button.pill label { color: #ffffff; font-weight: 600; }

.glassdeck button.np-open { padding: 2px; margin: -2px; border-radius: 10px; }
.glassdeck button.np-open:hover { background-color: alpha(%(fg)s, 0.08); }
.glassdeck separator { background-color: %(sep)s; min-height: 1px; margin: 4px 0; }
.glassdeck .art { border-radius: 8px; }

/* thin sliders (Settings > Sliders): slim track, small knob */
.glassdeck .thin scale { padding: 6px 0; }     /* room for the knob, which GTK cuts off otherwise */
.glassdeck .thin scale trough { min-height: 6px; border-radius: 3px; padding: 0 9px; }
.glassdeck .thin scale highlight { min-height: 6px; border-radius: 3px; margin: 0 -9px; }
.glassdeck .thin .slider-icon, .glassdeck .thin.icon-on-track .slider-icon { color: %(fg)s; }
.glassdeck .thin scale slider { min-width: 18px; min-height: 18px; margin: -6px 0; border-radius: 9px; }
.glassdeck .accent-icon { color: %(accent)s; }
.glassdeck .error { color: #ff453a; }
""" % {
        "fg": p["fg"], "dim": p["fg_dim"], "tile": m["tile"], "tile_hover": m["tile_hover"],
        "accent": accent, "off_circle": p["off_circle"], "off_icon": p["off_icon"],
        "track": slider_track, "fill": fill, "fill_icon": p["fill_icon"],
        "sep": p["sep"], "ts": text_shadow, "ff": _font_family(),
    } + light_extra + clear_extra
