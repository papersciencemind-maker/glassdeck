#!/usr/bin/env bash
# Build dist/glassdeck_<version>_all.deb  (needs dpkg-deb; fakeroot optional)
set -euo pipefail
umask 022
SRC="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(python3 -c "import sys; sys.path.insert(0, '$SRC'); import glassdeck; print(glassdeck.__version__)")"
BUILD="$(mktemp -d)"
ROOT="$BUILD/glassdeck"
trap 'rm -rf "$BUILD"' EXIT

install -d "$ROOT/DEBIAN" "$ROOT/usr/lib/glassdeck" "$ROOT/usr/bin" \
  "$ROOT/usr/share/applications" "$ROOT/etc/xdg/autostart" \
  "$ROOT/usr/share/icons/hicolor/scalable/apps" "$ROOT/usr/share/icons/hicolor/symbolic/apps" \
  "$ROOT/usr/share/doc/glassdeck"

cp -r "$SRC/glassdeck" "$SRC/bin" "$ROOT/usr/lib/glassdeck/"
find "$ROOT/usr/lib/glassdeck" -name '__pycache__' -prune -exec rm -rf {} +
chmod 755 "$ROOT/usr/lib/glassdeck/bin/glassdeck"
find "$ROOT/usr/lib/glassdeck/glassdeck" -type f -exec chmod 644 {} +
ln -s ../lib/glassdeck/bin/glassdeck "$ROOT/usr/bin/glassdeck"

# browser extension (copied to ~/.local/share/glassdeck-browser-extension at start)
install -d "$ROOT/usr/share/glassdeck/browser-extension"
install -m644 "$SRC"/browser-extension/* "$ROOT/usr/share/glassdeck/browser-extension/"

install -m644 "$SRC/data/glassdeck.svg" "$ROOT/usr/share/icons/hicolor/scalable/apps/"
install -m644 "$SRC/data/glassdeck-symbolic.svg" "$ROOT/usr/share/icons/hicolor/symbolic/apps/"
install -m644 "$SRC/README.md" "$ROOT/usr/share/doc/glassdeck/README.md"
cat > "$ROOT/usr/share/doc/glassdeck/copyright" <<TXT
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: glassdeck

Files: *
License: MIT
TXT

cat > "$ROOT/usr/share/applications/glassdeck.desktop" <<TXT
[Desktop Entry]
Type=Application
Name=GlassDeck
Comment=macOS-style Control Center
Exec=glassdeck --toggle
Icon=glassdeck
Categories=Settings;
Keywords=control;center;wifi;bluetooth;volume;brightness;
StartupNotify=false
TXT

# the editor's windows have a class of their own (so their corners get rounded): this gives them the icon
cat > "$ROOT/usr/share/applications/glassdeck-editor.desktop" <<TXT
[Desktop Entry]
Type=Application
Name=GlassDeck Editor
Exec=glassdeck --toggle
Icon=glassdeck
StartupWMClass=Glassdeck-editor
NoDisplay=true
TXT

cat > "$ROOT/etc/xdg/autostart/glassdeck.desktop" <<TXT
[Desktop Entry]
Type=Application
Name=GlassDeck
Comment=macOS-style Control Center
Exec=glassdeck
Icon=glassdeck
OnlyShowIn=X-Cinnamon;MATE;XFCE;
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=3
TXT
echo "/etc/xdg/autostart/glassdeck.desktop" > "$ROOT/DEBIAN/conffiles"

SIZE="$(du -sk "$ROOT/usr" "$ROOT/etc" | awk '{s+=$1} END {print s}')"
cat > "$ROOT/DEBIAN/control" <<TXT
Package: glassdeck
Version: $VERSION
Section: x11
Priority: optional
Architecture: all
Installed-Size: $SIZE
Depends: python3 (>= 3.8), python3-gi, python3-gi-cairo, python3-cairo, python3-xlib, gir1.2-gtk-3.0, gir1.2-xapp-1.0
Recommends: network-manager, bluez, rfkill, pulseaudio-utils | pipewire-pulse, gnome-screenshot, upower
Maintainer: GlassDeck <glassdeck@localhost>
Description: macOS-style Control Center for Linux Mint (Cinnamon)
 GlassDeck is a Control Center panel modelled on macOS: Wi-Fi, Bluetooth,
 Airplane Mode, Focus, Dark Mode, Night Light, brightness and volume
 sliders, Now Playing (MPRIS) and quick actions. It opens from the
 top-right hot corner, the panel tray icon or "glassdeck --toggle", and
 offers transparent and matte materials.
TXT

cat > "$ROOT/DEBIAN/postinst" <<'TXT'
#!/bin/sh
set -e
if [ "$1" = "configure" ] && command -v gtk-update-icon-cache >/dev/null; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
exit 0
TXT
cat > "$ROOT/DEBIAN/postrm" <<'TXT'
#!/bin/sh
set -e
if command -v gtk-update-icon-cache >/dev/null; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
exit 0
TXT
chmod 755 "$ROOT/DEBIAN/postinst" "$ROOT/DEBIAN/postrm"

# normalise permissions (files copied from the tree keep the user's umask)
find "$ROOT" -type d -exec chmod 755 {} +
find "$ROOT" -type f -exec chmod go-w {} +

mkdir -p "$SRC/dist"
OUT="$SRC/dist/glassdeck_${VERSION}_all.deb"
dpkg-deb --root-owner-group --build "$ROOT" "$OUT" >/dev/null
echo "$OUT"
