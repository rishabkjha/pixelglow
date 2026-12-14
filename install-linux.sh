#!/bin/sh
# Adds pixelglow to the app search (GNOME, KDE...) and a `pixelglow` command. Run from this folder.
set -e
here=$(cd "$(dirname "$0")" && pwd)
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
icons="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps"
mkdir -p "$apps" "$icons" "$HOME/.local/bin"
cp "$here/assets/pixelglow.png" "$icons/pixelglow.png"
sed "s#@SCRIPT@#$here/pixelglow.py#" "$here/assets/pixelglow.desktop" > "$apps/pixelglow.desktop"
chmod +x "$here/pixelglow.py"
ln -sf "$here/pixelglow.py" "$HOME/.local/bin/pixelglow"
update-desktop-database "$apps" 2>/dev/null || true
gtk-update-icon-cache -f -t "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" 2>/dev/null || true
echo "pixelglow is in your app search now; in a terminal, run: pixelglow --follow"
