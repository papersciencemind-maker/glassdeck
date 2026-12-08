# Experimental / shelved

**English** · [Tiếng Việt](README.vi.md)

## Transparent mode (shelved)

The code is still in the app, just hidden. It has two parts:

- the `"transparent"` palette in `glassdeck/style.py`;
- the `mode != "matte"` branches in `Panel._draw()` in `glassdeck/panel.py`.

To turn it back on for testing:

```bash
glassdeck --quit
GLASSDECK_EXPERIMENTAL=1 glassdeck &
GLASSDECK_EXPERIMENTAL=1 glassdeck --mode transparent
```

**Why it's shelved:** without blur behind the panel, text and icons are hard to read over bright or busy wallpapers.

## Ways to get blur later

1. **Snapshot blur** (`snapshot_blur.py`). Tried; this was the old "Translucent" mode. The blurred image is static, so it doesn't update when what's behind the panel changes.
2. **Cinnamon extension (JS).** Muffin has no blur-behind for X11 windows like KWin's `_KDE_NET_WM_BLUR_BEHIND_REGION`. An extension could place a `Clutter.Clone` of the desktop and windows, clipped to the panel area, with a `Clutter.BlurEffect`, right below the GlassDeck window's actor. GlassDeck would tell the extension the panel area over D-Bus or an X property. This is the only route to real-time blur on Cinnamon/X11. Watch out for: not cloning the GlassDeck window itself (recursion), and higher GPU use.
3. **"Tiles only" look.** The panel background becomes fully transparent and only the tiles float over the desktop. Readable with blur (option 2); without blur, each tile needs a strong drop shadow.

## Exact browser tab switching (hidden)

Made of the extension in `browser-extension/` and `glassdeck/bridge.py`. To turn it back on for testing:

```bash
glassdeck --quit
GLASSDECK_EXPERIMENTAL=1 glassdeck &
```

See section 5 of the [main README](../README.md) for installing the extension.
