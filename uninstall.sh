#!/usr/bin/env bash
# Removes GlassDeck (your config in ~/.config/glassdeck is kept unless --purge).
set -u
"$HOME/.local/bin/glassdeck" --quit >/dev/null 2>&1 || true
# Color Filters: turn them off and remove the small Cinnamon extension they use
if [[ -d "$HOME/.local/share/cinnamon/extensions/grayscale@glassdeck" ]]; then
  rm -f "$HOME/.config/glassdeck/colorfilter" "$HOME/.config/glassdeck/grayscale"
  python3 - <<'PY' 2>/dev/null || true
from gi.repository import Gio
s = Gio.Settings.new("org.cinnamon")
s.set_strv("enabled-extensions", [u for u in s.get_strv("enabled-extensions") if u != "grayscale@glassdeck"])
Gio.Settings.sync()
PY
  rm -rf "$HOME/.local/share/cinnamon/extensions/grayscale@glassdeck"
fi
# Glass blur extension (experimental material)
if [[ -d "$HOME/.local/share/cinnamon/extensions/blur@glassdeck" ]]; then
  rm -f "$HOME/.config/glassdeck/blur"
  python3 - <<'PY' 2>/dev/null || true
from gi.repository import Gio
s = Gio.Settings.new("org.cinnamon")
s.set_strv("enabled-extensions", [u for u in s.get_strv("enabled-extensions") if u != "blur@glassdeck"])
Gio.Settings.sync()
PY
  rm -rf "$HOME/.local/share/cinnamon/extensions/blur@glassdeck"
fi
# keyboard shortcuts set from GlassDeck
PYTHONPATH="$HOME/.local/share/glassdeck" python3 -c \
  'from glassdeck import shortcuts; shortcuts.remove_all()' 2>/dev/null || true
rm -rf "$HOME/.local/share/glassdeck" "$HOME/.cache/glassdeck"
rm -f "$HOME/.local/bin/glassdeck" \
      "$HOME/.local/share/applications/glassdeck.desktop" \
      "$HOME/.local/share/applications/glassdeck-editor.desktop" \
      "$HOME/.config/autostart/glassdeck.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/glassdeck.svg" \
      "$HOME/.local/share/icons/hicolor/symbolic/apps/glassdeck-symbolic.svg"
# keep the user icon cache in sync, or panels may show a broken (black) icon
gtk-update-icon-cache -q -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
[[ "${1:-}" == "--purge" ]] && rm -rf "$HOME/.config/glassdeck"
echo "GlassDeck removed."
