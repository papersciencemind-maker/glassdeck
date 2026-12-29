#!/usr/bin/env bash
# GlassDeck installer (per user, no sudo needed).
#   ./install.sh            install + start + open at login
#   ./install.sh --no-autostart
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/glassdeck"
BIN="$HOME/.local/bin"
ICONS="$HOME/.local/share/icons/hicolor"
AUTOSTART=1
[[ "${1:-}" == "--no-autostart" ]] && AUTOSTART=0

echo "• Checking dependencies…"
missing=()
python3 -c 'import gi; gi.require_version("Gtk","3.0"); from gi.repository import Gtk' 2>/dev/null || missing+=(python3-gi gir1.2-gtk-3.0)
python3 -c 'import cairo' 2>/dev/null || missing+=(python3-gi-cairo python3-cairo)
python3 -c 'import Xlib' 2>/dev/null || missing+=(python3-xlib)
python3 -c 'import gi; gi.require_version("XApp","1.0")' 2>/dev/null || missing+=(gir1.2-xapp-1.0)
for c in nmcli bluetoothctl rfkill pactl gnome-screenshot; do
  command -v "$c" >/dev/null || echo "  (optional) '$c' not found – that control will be hidden"
done
if ((${#missing[@]})); then
  echo "  Missing packages: ${missing[*]}"
  echo "  Install them with:  sudo apt install ${missing[*]}"
  exit 1
fi

echo "• Copying files to $DEST"
rm -rf "$DEST"
mkdir -p "$DEST" "$BIN"
cp -r "$SRC/glassdeck" "$SRC/bin" "$SRC/data" "$SRC/browser-extension" "$DEST/"
find "$DEST" -name '__pycache__' -prune -exec rm -rf {} +
chmod +x "$DEST/bin/glassdeck"
ln -sf "$DEST/bin/glassdeck" "$BIN/glassdeck"

echo "• Installing icons and menu entry"
mkdir -p "$ICONS/scalable/apps" "$ICONS/symbolic/apps" "$HOME/.local/share/applications"
cp "$SRC/data/glassdeck.svg" "$ICONS/scalable/apps/glassdeck.svg"
cp "$SRC/data/glassdeck-symbolic.svg" "$ICONS/symbolic/apps/glassdeck-symbolic.svg"
gtk-update-icon-cache -q -t "$ICONS" 2>/dev/null || true
cat > "$HOME/.local/share/applications/glassdeck.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=GlassDeck
Comment=macOS-style Control Center
Exec=$BIN/glassdeck --toggle
Icon=glassdeck
Categories=Settings;
Keywords=control;center;wifi;bluetooth;volume;brightness;
StartupNotify=false
DESK
printf '[Desktop Entry]\nType=Application\nName=GlassDeck Editor\nExec=%s/glassdeck --toggle\nIcon=glassdeck\nStartupWMClass=Glassdeck-editor\nNoDisplay=true\n' "$BIN" \
  > "$HOME/.local/share/applications/glassdeck-editor.desktop"

if ((AUTOSTART)); then
  echo "• Enabling open at login"
  mkdir -p "$HOME/.config/autostart"
  cat > "$HOME/.config/autostart/glassdeck.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=GlassDeck
Comment=macOS-style Control Center
Exec=$BIN/glassdeck
Icon=glassdeck
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=3
DESK
fi

echo "• Starting GlassDeck"
"$BIN/glassdeck" --quit >/dev/null 2>&1 || true
sleep 0.5
setsid "$BIN/glassdeck" >/dev/null 2>&1 < /dev/null &
echo
echo "Done. Move the pointer into the top-right corner, click the panel icon,"
echo "or run:  glassdeck --toggle"
if gsettings get org.cinnamon hotcorner-layout 2>/dev/null | grep -q "^\['[^']*', '[^:]*:true"; then
  echo
  echo "Note: Cinnamon's own top-right hot corner is ON and will fire first."
  echo "      Turn it off in GlassDeck › Edit GlassDeck…, or System Settings › Hot Corners."
fi
