#!/bin/sh
# Installs pixelglow on macOS (untested on real hardware): builds ~/Applications/pixelglow.app
# so Spotlight and Launchpad find it, copies the script to ~/.pixelglow and adds a `pixelglow`
# command. Run from this folder: sh install-macos.sh
set -e
here=$(cd "$(dirname "$0")" && pwd)
home_dir="$HOME/.pixelglow"
app="$HOME/Applications/pixelglow.app"
mkdir -p "$home_dir" "$app/Contents/MacOS" "$app/Contents/Resources" "$HOME/.local/bin"
cp "$here/pixelglow.py" "$home_dir/pixelglow.py"
chmod +x "$home_dir/pixelglow.py"

# Icon: .png -> .icns with the tools macOS ships with
iconset=$(mktemp -d)/pixelglow.iconset
mkdir -p "$iconset"
for s in 16 32 64 128 256; do
  sips -z $s $s "$here/assets/pixelglow.png" --out "$iconset/icon_${s}x${s}.png" >/dev/null
done
for s in 16 32 128; do
  cp "$iconset/icon_$((s * 2))x$((s * 2)).png" "$iconset/icon_${s}x${s}@2x.png"
done
iconutil -c icns "$iconset" -o "$app/Contents/Resources/pixelglow.icns"

cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>pixelglow</string>
  <key>CFBundleDisplayName</key><string>pixelglow</string>
  <key>CFBundleIdentifier</key><string>io.github.rishabkjha.pixelglow</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>pixelglow</string>
  <key>CFBundleIconFile</key><string>pixelglow</string>
  <key>LSUIElement</key><true/>
</dict>
</plist>
PLIST

# The app opens a terminal window (iTerm if installed, else Terminal) running pixelglow
cat > "$app/Contents/MacOS/pixelglow" <<'LAUNCH'
#!/bin/sh
p="$HOME/.pixelglow/pixelglow.py"
if [ -d /Applications/iTerm.app ]; then
  osascript -e "tell application \"iTerm\" to create window with default profile command \"python3 $p --follow\""
else
  osascript -e "tell application \"Terminal\" to do script \"clear; python3 '$p' --follow; exit\"" \
            -e 'tell application "Terminal" to activate'
fi
LAUNCH
chmod +x "$app/Contents/MacOS/pixelglow"

ln -sf "$home_dir/pixelglow.py" "$HOME/.local/bin/pixelglow"
mdimport "$app" 2>/dev/null || true
echo "pixelglow.app is in ~/Applications (Spotlight: pixelglow)."
echo "For browser players: brew install media-control   For the big font: pip3 install pillow"
echo "Command: ~/.local/bin/pixelglow --follow (add ~/.local/bin to your PATH if needed)"
