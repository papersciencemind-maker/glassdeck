# GlassDeck

**English** · [Tiếng Việt](README.vi.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [한국어](README.ko.md)

☕ Support my work: https://ko-fi.com/jimmakearts

A macOS-style Control Center for **Linux Mint (Cinnamon, X11)**. Written in Python + GTK3; no root needed to run it.

<p align="center">
  <img src="docs/images/panel-main.png" width="280" alt="GlassDeck panel">
  <img src="docs/images/color-filters.gif" width="520" alt="Color Filters: choosing Red–Green correction">
</p>

## Install

Download the `.deb` from the [latest release](https://github.com/papersciencemind-maker/glassdeck/releases/latest) and install it:

```bash
sudo apt install ./glassdeck_1.31.1_all.deb
```

Then move the pointer into the top-right corner of the screen, or click the GlassDeck icon in the panel.

## 1. How the macOS Control Center works

Summary based on macOS Ventura/Sonoma/Sequoia:

| macOS | GlassDeck |
|---|---|
| Opens from an icon at the right of the menu bar; the panel drops down at the **top-right** | Moving the pointer into the top-right corner **opens it instantly** (hot corner). You can also click the panel icon or run `glassdeck --toggle` |
| Rounded panel with a "vibrancy" material | **Solid** material (Transparent is shelved, see `experimental/`) |
| Rounded modules on a 4-column grid | Same layout |
| Large connectivity tile: Wi‑Fi, Bluetooth, AirDrop. Click the icon to toggle, the label to open the detail list | Wi‑Fi, Bluetooth, **Airplane Mode** (Linux has no AirDrop). Click the label to open the network or device list |
| Focus (Do Not Disturb), Stage Manager, Screen Mirroring | Focus (silences Cinnamon notifications), **Dark Mode**, **Night Light** |
| Thick Display and Sound sliders with the icon inside | Same, plus a **Microphone** slider. Click the icon to mute, `›` to pick the output or input device |
| Wi‑Fi page also lists VPN and wired networks | The Wi‑Fi page has **Ethernet** and **VPN** sections (on/off), shown only when present. The Wi‑Fi row adds "· VPN" while a VPN is up |
| Per-app volume | The Sound page (`›`) has an **Applications** section: a volume slider for each app playing audio; click its icon to mute that app |
| Bluetooth module lists nearby devices to connect | **Scan for Devices** on the Bluetooth page lists nearby devices under *Other Devices* (stops after 30 s). Click one to pair and connect; PIN prompts come from blueman |
| Battery % of AirPods / Bluetooth devices | Bluetooth device battery read from BlueZ, shown on the Bluetooth row and in the device list |
| "Edit Controls": choose which modules show and their order | **Edit Controls…**: show/hide each tile, reorder modules |
| Hot corner doesn't fire over full-screen video or games | Same (can be turned off in settings) |
| Now Playing: artwork, title, playback buttons | Read over MPRIS (Spotify, Chrome, Brave, Firefox, VLC, Rhythmbox…). Click it to jump to the playing app. A slider sets that app's own volume, and **×** hides the tile until something plays again |
| Accessibility shortcut: Color Filters (Grayscale, color-blindness correction) | **Color Filters** tile: a paper-like black-and-white screen for writing and reading, or correction for red–green and blue–yellow color blindness. See [Color Filters](#color-filters) |
| Display mirroring, external screens | **Displays** tile (or the › next to Display): *Laptop Screen Only*, *Duplicate*, *Extend*, *Second Screen Only*. See [Displays](#displays) |
| Extra modules: keyboard brightness, battery… | Keyboard brightness, Keep Awake (Caffeine), Screenshot, Lock Screen, battery % |
| Click outside or press Esc to close; fades and slides in | Same |

## 2. Appearance

**Language** (Settings › Language): Auto follows the system language; you can also pick English, Tiếng Việt, 简体中文, 日本語 or 한국어. Changing it restarts GlassDeck. Translations live in `glassdeck/i18n_data.py`; a text without a translation shows in English.

**Material** (Settings, experimental): **Solid** is a panel you cannot see through, easiest to read. **Frosted** blurs the desktop and windows behind the panel live (a small Cinnamon extension does it, installed when you pick Frosted) with a light glass rim. **Clear** removes the panel background so only the tiles float over the desktop; text without a tile behind it turns black with a white halo. **Sliders**: Thick (default) or Thin. Appearance can be **Light / Dark / Auto**. Auto follows your GTK theme: light or dark as the theme really is, plus its accent color, and it changes the moment you switch theme (an accent you picked yourself is kept).

**Transparent** is shelved because Cinnamon can't do real-time blur behind a window yet. The code is kept and can be turned on with `GLASSDECK_EXPERIMENTAL=1`. See [experimental/README.md](experimental/README.md).

## 3. Installing

From the release `.deb` (system-wide), see [Install](#install) above. To build the `.deb` yourself:

```bash
./packaging/build-deb.sh                      # writes dist/glassdeck_<version>_all.deb
sudo apt install ./dist/glassdeck_1.31.1_all.deb
```

The package installs to `/usr/lib/glassdeck`, provides `/usr/bin/glassdeck`, and starts at login via `/etc/xdg/autostart`. Remove it with `sudo apt remove glassdeck`. If a Color Filter is on, turn it off first (or disable *GlassDeck Color Filters* in *System Settings › Extensions*): the screen would otherwise stay filtered.

**Updates:** a `.deb` installed by hand isn't known to the Update Manager, so GlassDeck checks GitHub once a day. When a new version is out, an **Update available** bar appears at the bottom of the panel: click it and GlassDeck downloads the new `.deb`, checks it (SHA-256 from GitHub, package name and version), installs it after asking for your password, and restarts into it. The **×** hides the bar until the next version. *Edit GlassDeck… › Updates* has **Check Now** and a switch to turn the daily check off. The check sends no personal data, but GitHub does see your IP address. (Versions before 1.11 don't check, so update those by hand once.)

Or install for your user only, without a package:

```bash
./install.sh
```

This copies GlassDeck to `~/.local/share/glassdeck`, creates `~/.local/bin/glassdeck`, adds it to the app menu, turns on **start at login** and starts it. Use `./install.sh --no-autostart` to skip start at login. Uninstall with `./uninstall.sh` (add `--purge` to remove the config too).

Required libraries (preinstalled on Linux Mint): `python3-gi`, `gir1.2-gtk-3.0`, `python3-gi-cairo`, `gir1.2-xapp-1.0`, `python3-xlib`. System tools used: `nmcli`, `bluetoothctl`, `rfkill`, `pactl`, `gnome-screenshot`. If a tool is missing, its control is hidden.

> ⚠️ **Hot corner conflict:** if Cinnamon has an action on the top-right corner (e.g. Scale), it runs before GlassDeck. Turn it off in **Edit GlassDeck…** (there's a button for it) or in *System Settings › Hot Corners*.

## 4. Usage

Ways to open the panel:

- Touch the top-right corner: the panel opens instantly. To avoid opening it by accident, choose *Hold* in Edit GlassDeck… so you have to rest the pointer there for N seconds (a small progress ring shows).
- Click the GlassDeck icon in the Cinnamon panel.
- Run `glassdeck --toggle`. You can bind this to a key in *Keyboard › Shortcuts › Custom*.

Other commands:

```
glassdeck                    run in the background (daemon)
glassdeck --toggle | --show | --hide
glassdeck --grayscale          turn the color filter on/off
glassdeck --page wifi|bluetooth|sound|mic|settings|edit
glassdeck --mode matte
glassdeck --trigger hotcorner|dwell|off   (hotcorner = instant)
glassdeck --quit
```

Settings live in the panel under **Edit GlassDeck…**:

- material, appearance
- corner trigger (*Instant*, *Hold* for N seconds, *Off*)
- hold time
- show/hide the panel icon
- start at login
- ignore the corner while a full-screen app is active
- **Edit Controls…**: show/hide each tile (Airplane Mode, Focus, Dark Mode, Night Light, Keyboard Brightness, Keep Awake, Color Filters, Displays, Screenshot, Lock Screen, Battery) and reorder the modules (Display, Sound, Microphone, Now Playing, Quick actions). Includes a Reset button.

While the panel is open, everything updates live from system events: volume keys, plugging in headphones, Bluetooth connecting, the track changing… There's no periodic polling. When the panel closes, the watchers (`pactl subscribe`, `nmcli monitor`, `rfkill event`) stop too. The volume, mute, microphone-mute and brightness keys (Fn+F-keys or a volume knob) keep working while the panel is open, and the sliders move as you press them.

### Keyboard shortcuts

**Screenshot with editor.** Click the Screenshot tile (or run `glassdeck --snip`, or give *Screenshot with editor* a key in Keyboard Shortcuts; the system's own screenshot keys stay as they are) and the screen freezes: drag a rectangle, then draw on it with a frosted-glass toolbar: line, arrow, rectangle, filled box, ellipse, filled ellipse, pen, highlighter (**Brush** or **Shape**), text, step numbers and pixelate. Hold **Ctrl** while drawing for a perfect square or circle, or a line or arrow that is straight or at 45°. *Line style* makes lines, arrows, outlines and pen strokes solid, dashed, dotted, dash-dot, or a trail of hearts, flowers, stars and more. A side card beside the selection has 18 preset colours, a full colour picker with a box for the hex code, an **eyedropper** that takes a colour from anywhere on the screen, and the colours used last, **opacity** and **size** sliders (the mouse wheel changes size too), for text the font, a size from 8 to 200 points, bold, italic, underline and left / centre / right alignment, a **Layers** switch, a **Rounded corners** switch (squircle corners on saved, copied and pinned shots; square by default) and the layer list. With Layers on, every shape stays separate: hide, delete, select and reorder them in the list, hold **Ctrl and drag** a shape to move it, or use *Edit shapes* to restyle one; switch Layers off to draw flat like Flameshot. Enter copies, Ctrl+S saves to Pictures, the pin button leaves it floating on the screen, Ctrl+Z / Ctrl+Shift+Z undo and redo, Ctrl+A selects the whole screen, Space or right-click hides the panels, F1 toggles the on-screen tips, Esc cancels. The toolbar steps aside while you draw, and the side card docks on the screen edge when the selection is too big. Right-click the tile for Entire Screen / Window / Selection. Turn the editor off in Settings › *Area screenshots open the editor* to get the plain area screenshot back.

**Window capture.** On the capture screen, hold **Alt** and click a window to select exactly that window (the window itself, even where another window covers it).

**Editor.** *Open in editor* (in the capture screen's side card, or a pinned picture's menu) opens the shot in its own window with the layers still editable: put it on a backdrop (colourful abstract, black, grey, white, a custom colour, none, or your own images from a folder you choose), set the margin and the corner rounding, add a title and a caption, then copy, save, save as or pin it. Hold Ctrl to see move badges on your shapes; a selected shape has handles to resize it. Pinned pictures have a right-click menu (copy, save as, keep on top or not, hide, close all).

*Edit GlassDeck… › Keyboard Shortcuts…* sets a key for: open / close the panel, the Displays page, color filter on / off, each filter (Grayscale and the three color-blindness corrections), Night Light, Dark Mode, Focus and Keep Awake. Click an action and press the keys (with Ctrl, Alt or Super); Backspace removes it. **Use suggested shortcuts** fills in the unset ones and skips any that are taken. Nothing is bound until you choose to. They are ordinary Cinnamon custom shortcuts, so they work with the panel closed. The same page shows your screenshot keys (Print and friends, which belong to Cinnamon). While the panel is open, other shortcuts work too and it stays where it is as long as the pointer is on it, so it can be in a screenshot; it closes when the pointer leaves. On its Settings pages only a click outside closes it.

The commands behind them also work from a terminal or script: `glassdeck --filter grayscale|deutan|protan|tritan|crt`, `glassdeck --do dark|night|focus|awake`, `glassdeck --page display`.

### Color Filters

Like *Accessibility › Color Filters* on a phone. **Click** the **Color Filters** tile to turn the filter on or off; **right-click** it to choose the filter and its intensity:

- **Grayscale**: black and white.
- **Red–Green**: two kinds, *Deuteranomaly* (green weak, the most common) and *Protanomaly* (red weak).
- **Blue–Yellow**: *Tritanomaly* (blue weak).
- **CRT monitor**: scan lines, phosphor stripes and darker corners, like an old screen, for retro games. It covers full-screen games too. [Nine kinds to choose from](#crt-monitor).

<img src="docs/images/panel-filters.png" width="300" alt="The Color Filters page">

#### Grayscale

<img src="docs/images/grayscale.gif" width="640" alt="Turning on Grayscale from the panel">

Grayscale turns the whole screen black and white. Color is what pulls the eye: red badges, bright icons, colorful thumbnails. Without it, the screen gets quieter and the words come forward.

- **Writing:** a plain, paper-like page with fewer things competing for attention.
- **Reading documents and PDFs:** closer to reading on paper or an e-ink reader, and easier on the eyes in long sessions.
- **Winding down at night:** combine it with Night Light for a softer, less stimulating screen.
- **Checking a design:** see at a glance whether text and shapes still stand out without color (contrast / value check).

#### CRT monitor

Old games were drawn for the screens of their day. This filter brings such a screen back, over your games and emulators, in a window or full screen.

<img src="docs/images/crt-before-after.jpg" width="830" alt="The same waterfall as sharp pixels and through the CRT filter: the stripes become see-through water with a hero behind it">

**Console on a TV** does what a TV's video cable did: it smears the picture sideways by about two of the game's pixels. Many old games drew only every other column of a waterfall or a shadow and counted on that; on today's screens you see stripes, here you see through the water again.

<img src="docs/images/panel-crt.png" width="260" align="right" alt="The CRT part of the Color Filters page">

**Size of the game's pixels** has to match the game for this. *Auto* suits most full-screen console games; in a window, drag the slider until the stripes disappear.

The other kinds:

- **Standard tube**: scan lines and phosphor stripes, a bit of glow
- **Arcade cabinet**: deep scan lines, vivid colors
- **Living-room TV**: soft, with a little color bleeding
- **Worn-out TV**: faded, with a ghost image and dark corners
- **PC monitor**: the finest and easiest to read
- **B&W TV**, **green** and **amber terminal**: one color

From a terminal: `glassdeck --crt blend` (or `classic`, `arcade`, `tv`, `worn`, `pc`, `bw`, `green`, `amber`) turns it on, `glassdeck --filter crt` turns it on or off.

<br clear="right">

<img src="docs/images/crt-kinds.jpg" width="830" alt="The nine kinds of CRT">

<img src="docs/images/crt-scenes.jpg" width="830" alt="The nine kinds of CRT">

*The scenes were drawn for these pictures; they are not real games. Turn off the CRT or smoothing filter of your emulator, or the two effects add up.*

#### Color-blindness correction

About 1 in 12 men and 1 in 200 women see some colors as alike: often red and green, more rarely blue and yellow. The correction filters move those colors apart so they are easier to tell: in charts, maps, status lights, highlighted code, games. Pick the kind that matches your eyes and set the intensity until confusable colors look clearly different.

![Before and after: a red–green chart as seen with red–green color blindness, without and with the filter](docs/images/colorblind-before-after.png)

It does not give back normal color vision, and it shifts other colors a little too. It is new, so feedback from color-blind users is especially welcome (see [Feedback wanted](#8-feedback-wanted)).

The filter stays on until you turn it off, even across logins. `glassdeck --grayscale` turns the chosen filter on or off, so you can give it a keyboard shortcut in *Keyboard › Shortcuts › Custom*.

It's done by Cinnamon's compositor (a small Cinnamon extension GlassDeck installs and enables the first time you use it). Your color profile / calibration and Night Light are not touched. The mouse pointer is not filtered, and some full-screen games or videos may show unfiltered.

Config is stored in `~/.config/glassdeck/config.json`, which also has `corner_size`, `accent` and `show_dwell_indicator`.

Resource use: about 60–75 MB RAM, and close to 0% CPU while idle.

### Displays

For an external monitor or a projector, like Windows' Win+P. Click the **Displays** tile (or the **›** next to *Display*) and pick:

- **Laptop Screen Only**: the other screens are turned off.
- **Duplicate**: the same picture everywhere, at the largest resolution all screens share. Use it for presenting.
- **Extend**: the other screen becomes more desktop, to the right of the laptop screen.
- **Second Screen Only**: the laptop screen is turned off.

Cinnamon then asks *Keep these display settings?*. If you don't answer, it goes back by itself after a few seconds, so a projector that shows nothing can't leave you stuck. Cinnamon remembers the choice for that monitor. To place the screen elsewhere or change its resolution, use **Display Settings…** at the bottom of the page.

## 5. Browser extension: jump to the exact tab

> **Hidden for now.** By default, clicking Now Playing only raises the browser window. To try the feature below, run GlassDeck with `GLASSDECK_EXPERIMENTAL=1`.

Clicking Now Playing raises the app that's playing. For browsers, the **GlassDeck Media Bridge** extension lets it switch to the exact tab (e.g. the right YouTube tab). It works in Chrome, Brave and other Chromium-based browsers.

**How it works:**

- GlassDeck runs a WebSocket server on `127.0.0.1:47819`.
- The extension connects to it. Connections that don't come from the right extension ID are refused, so web pages can't talk to it.
- When you click Now Playing, GlassDeck sends the track title to the extension. The extension finds the tab playing it and switches to it, then GlassDeck raises the browser window.
- This also works with Brave as a Flatpak, which can't use regular "native messaging" but does have network access.

**Installing the extension** (once per browser). GlassDeck copies the extension to `~/.local/share/glassdeck-browser-extension`. Then:

1. Open `chrome://extensions` (or `brave://extensions`).
2. Turn on **Developer mode**.
3. Click **Load unpacked** and choose that folder. In the file picker, press `Ctrl+L` and paste the path.

For **Brave Flatpak**, grant read access to that folder first, then restart Brave:

```bash
flatpak override --user --filesystem=~/.local/share/glassdeck-browser-extension:ro com.brave.Browser
```

Check the connection with `glassdeck --extension`, or see *Browser tab switching* in **Edit GlassDeck…**.

## 6. Replacing the panel's Wi‑Fi, sound and Bluetooth applets

GlassDeck covers what the Wi‑Fi and sound applets do, so you can remove those two from the Cinnamon panel. Keeping the battery applet is handy so the battery % is always visible.

For Bluetooth, **don't remove blueman**: it handles pairing dialogs (PIN) and file transfers. Just hide its icon with an empty `~/.local/bin/blueman-tray` script that exits immediately. That replaces blueman's tray icon while the background service keeps working (this relies on `~/.local/bin` coming first in `PATH`).

Back up your panel setup before removing anything (`gsettings get org.cinnamon enabled-applets`) so you can restore it later.

## 7. Code layout

```
bin/glassdeck          launcher
glassdeck/app.py       Gtk.Application (single instance), CLI, hot corner watcher, tray, caffeine, autostart
glassdeck/panel.py     the panel window: cairo drawing, Wi‑Fi/Bluetooth/Sound/Settings pages, grab and closing
glassdeck/widgets.py   macOS-style controls (tiles, round buttons, sliders, segmented)
glassdeck/style.py     CSS generated per material × appearance
glassdeck/live.py      live updates from events (pactl, nmcli, rfkill, D-Bus, gsettings)
glassdeck/backends.py  system integration: nmcli, bluetoothctl, rfkill, pactl, gsettings, Cinnamon and UPower D-Bus, MPRIS
glassdeck/bridge.py    WebSocket server for the browser extension
browser-extension/     "GlassDeck Media Bridge" extension (Chrome/Brave, MV3)
experimental/          shelved code: Transparent, snapshot blur
```

**Limitations:**

- X11 only. Cinnamon uses X11 by default; on Wayland the global pointer position can't be read.

## 8. Feedback wanted

**Tested by the author, more reports welcome.** These work on the author's machine; reports from other hardware help a lot:

- Connecting / disconnecting a Bluetooth device, and pairing a new one from *Other Devices*
- Joining a new Wi‑Fi network with a password

**Not tested yet.** Written, but not tried on real hardware:

- Connecting / disconnecting VPN and Ethernet (Wi‑Fi page)
- Bluetooth device battery (BlueZ `Battery1`)

**Especially wanted: color-blind users.** Do the Red–Green or Blue–Yellow filters help you tell colors apart? Which kind and intensity work for you?

Please [open an issue](https://github.com/papersciencemind-maker/glassdeck/issues) with what you tried and what happened.

## 9. License

MIT — see [LICENSE](LICENSE).
