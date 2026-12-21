"""Line styles for the screenshot shapes: dashes, dots, or small pictures
(hearts, flowers, stars...) stamped along the line.  Drawn with cairo, so no
font or image is needed."""
import math

import cairo

DASHES = ("solid", "dash", "dot", "dashdot")
STAMPS = ("heart", "flower", "star", "sparkle", "diamond", "leaf", "paw", "note")
STYLES = DASHES + STAMPS


def stamp_size(width):
    """How big one picture is for a given line width."""
    return 8 + width * 2.2


def set_dash(cr, style, width):
    if style == "dash":
        cr.set_dash([max(width * 2.5, 9), max(width * 2.4, 8)])
    elif style == "dot":
        cr.set_dash([0.01, max(width * 2.2, 5)])        # round caps make the dots
    elif style == "dashdot":
        gap = max(width * 2.2, 6)
        cr.set_dash([max(width * 3, 11), gap, 0.01, gap])


def stamp(cr, kind, x, y, r, rgb):
    """One picture of radius r centred on (x, y)."""
    cr.save()
    cr.translate(x, y)
    cr.scale(r, r)
    cr.set_source_rgb(*rgb)
    cr.new_path()
    if kind == "heart":
        cr.move_to(0, 0.9)
        cr.curve_to(-1.5, -0.05, -0.75, -1.2, 0, -0.42)
        cr.curve_to(0.75, -1.2, 1.5, -0.05, 0, 0.9)
        cr.fill()
    elif kind == "flower":
        for i in range(5):
            a = -math.pi / 2 + i * 2 * math.pi / 5
            cr.new_sub_path()
            cr.arc(math.cos(a) * 0.52, math.sin(a) * 0.52, 0.47, 0, 2 * math.pi)
        cr.fill()
        yellow = rgb[0] > 0.8 and rgb[1] > 0.6 and rgb[2] < 0.4
        cr.set_source_rgb(*((1, 1, 1) if yellow else (1.0, 0.82, 0.1)))
        cr.arc(0, 0, 0.3, 0, 2 * math.pi)
        cr.fill()
    elif kind == "star":
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            d = 1.05 if i % 2 == 0 else 0.47
            cr.line_to(math.cos(a) * d, math.sin(a) * d)
        cr.close_path()
        cr.fill()
    elif kind == "sparkle":
        cr.move_to(0, -1.05)
        for x1, y1 in ((1.05, 0), (0, 1.05), (-1.05, 0), (0, -1.05)):
            px, py = cr.get_current_point()
            cr.curve_to(px * 0.18, py * 0.18, x1 * 0.18, y1 * 0.18, x1, y1)
        cr.fill()
    elif kind == "diamond":
        cr.move_to(0, -1)
        cr.line_to(0.72, 0)
        cr.line_to(0, 1)
        cr.line_to(-0.72, 0)
        cr.close_path()
        cr.fill()
    elif kind == "leaf":
        cr.move_to(-0.85, 0.85)
        cr.curve_to(-1.0, -0.45, -0.1, -1.0, 0.9, -0.9)
        cr.curve_to(1.0, 0.1, 0.45, 1.0, -0.85, 0.85)
        cr.fill()
    elif kind == "paw":
        cr.save()
        cr.translate(0, 0.38)
        cr.scale(0.62, 0.5)
        cr.arc(0, 0, 1, 0, 2 * math.pi)
        cr.restore()
        cr.fill()
        for tx, ty in ((-0.75, -0.12), (-0.3, -0.62), (0.3, -0.62), (0.75, -0.12)):
            cr.arc(tx, ty, 0.25, 0, 2 * math.pi)
            cr.fill()
    elif kind == "note":
        cr.save()
        cr.translate(-0.28, 0.58)
        cr.rotate(-0.35)
        cr.scale(0.48, 0.35)
        cr.arc(0, 0, 1, 0, 2 * math.pi)
        cr.restore()
        cr.fill()
        cr.set_line_width(0.18)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.move_to(0.1, 0.52)
        cr.line_to(0.1, -0.85)
        cr.curve_to(0.3, -0.45, 0.85, -0.45, 0.68, 0.15)
        cr.stroke()
    cr.restore()


def _segments(cr):
    """The current path as straight pieces."""
    segs, start, cur = [], None, None
    for kind, pts in cr.copy_path_flat():
        if kind == cairo.PATH_MOVE_TO:
            start = cur = pts
        elif kind == cairo.PATH_LINE_TO:
            segs.append((cur, pts))
            cur = pts
        elif kind == cairo.PATH_CLOSE_PATH and cur is not None:
            segs.append((cur, start))
            cur = start
    return segs


def _along(segs, closed, step):
    """Evenly spaced points along the pieces, about step apart."""
    lengths = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segs]
    total = sum(lengths)
    if total <= 0:
        return []
    n = max(1, int(round(total / step)))
    wanted = [total * i / n for i in range(n if closed else n + 1)]
    out, done, i = [], 0.0, 0
    for (a, b), length in zip(segs, lengths):
        while i < len(wanted) and wanted[i] <= done + length + 1e-6:
            t = (wanted[i] - done) / length if length else 0
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            i += 1
        done += length
    return out


def stroke(cr, style, width, rgb, closed=False):
    """Stroke the current path of cr in the given style."""
    if style in STAMPS:
        size = stamp_size(width)
        points = _along(_segments(cr), closed, size * 1.22)
        cr.new_path()
        for x, y in points:
            stamp(cr, style, x, y, size / 2, rgb)
        return
    cr.save()
    cr.set_line_width(width)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    set_dash(cr, style, width)
    cr.stroke()
    cr.restore()
