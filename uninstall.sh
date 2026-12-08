#!/usr/bin/env bash
# Removes GlassDeck (your config in ~/.config/glassdeck is kept unless --purge).
set -u
"$HOME/.local/bin/glassdeck" --quit >/dev/null 2>&1 || true
rm -rf "$HOME/.local/share/glassdeck"
rm -f "$HOME/.local/bin/glassdeck" \
      "$HOME/.local/share/applications/glassdeck.desktop" \
      "$HOME/.config/autostart/glassdeck.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/glassdeck.svg" \
      "$HOME/.local/share/icons/hicolor/symbolic/apps/glassdeck-symbolic.svg"
# keep the user icon cache in sync, or panels may show a broken (black) icon
gtk-update-icon-cache -q -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
[[ "${1:-}" == "--purge" ]] && rm -rf "$HOME/.config/glassdeck"
echo "GlassDeck removed."
