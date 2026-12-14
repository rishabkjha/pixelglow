#!/data/data/com.termux/files/usr/bin/sh
# Installs pixelglow in Termux on Android (untested on a real phone). Run from this folder:
#   sh install-termux.sh
set -e
here=$(cd "$(dirname "$0")" && pwd)
pkg install -y python python-pillow termux-api
echo "Optional: pkg install mpv ffmpeg   (playing local audio files, album colours)"
# Android has no /usr/bin/env, and shortcuts run without Termux's workaround: use the real path
sed "1s|.*|#!$PREFIX/bin/python3|" "$here/pixelglow.py" > "$PREFIX/bin/pixelglow"
chmod +x "$PREFIX/bin/pixelglow"
# A home-screen shortcut through the Termux:Widget app (if you use it)
mkdir -p "$HOME/.shortcuts"
printf '#!/data/data/com.termux/files/usr/bin/sh\nexec %s --follow\n' "$PREFIX/bin/pixelglow" > "$HOME/.shortcuts/pixelglow"
chmod 700 "$HOME/.shortcuts/pixelglow"
# its logo: Termux:Widget shows ~/.shortcuts/icons/<name>.png on the home-screen shortcut
mkdir -p "$HOME/.shortcuts/icons"
cp "$here/assets/pixelglow.png" "$HOME/.shortcuts/icons/pixelglow.png"
chmod 700 "$HOME/.shortcuts" "$HOME/.shortcuts/icons"
chmod 600 "$HOME/.shortcuts/icons/pixelglow.png"
# The same shortcut for the Termux:Widget app's CREATE SHORTCUTS button (phones that hide the 1x1 widget)
mkdir -p "$HOME/.termux/widget/dynamic_shortcuts"
cp "$HOME/.shortcuts/pixelglow" "$HOME/.termux/widget/dynamic_shortcuts/pixelglow"
chmod 700 "$HOME/.termux/widget" "$HOME/.termux/widget/dynamic_shortcuts" "$HOME/.termux/widget/dynamic_shortcuts/pixelglow"
# Extra keys for the controls, unless you already set your own
props="$HOME/.termux/termux.properties"
if [ ! -f "$props" ] || ! grep -q '^extra-keys' "$props"; then
  mkdir -p "$HOME/.termux"
  echo "extra-keys = [['ESC','[',']','-','+','UP','SPACE'],['n','p','c','LEFT','DOWN','RIGHT','q']]" >> "$props"
  termux-reload-settings 2>/dev/null || true
fi
echo "Done. Run: pixelglow --follow   (turn the phone sideways for bigger lyrics)"
echo "Home-screen icon: long-press the home screen > Widgets > Termux:Widget > 'Termux shortcut' > pixelglow"
