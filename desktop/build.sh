#!/bin/zsh
# Builds Courtside.app for this checkout.
#
#   desktop/build.sh            # builds desktop/build/Courtside.app
#   desktop/build.sh --install  # also copies it to /Applications (or ~/Applications)
#   desktop/build.sh --portable # a shareable build (desktop/build/portable/Courtside.app) that installs itself into
#                               # ~/Library/Application Support/Courtside; desktop/package.sh wraps it into a .dmg
#
# The app records this repository's path, so rebuild it if you move the folder.
# Override defaults with COURTSIDE_PORT (4310) or COURTSIDE_PYTHON (venv/bin/python).
set -euo pipefail

DESKTOP="${0:A:h}"
REPO="${DESKTOP:h}"
BUILD="$DESKTOP/build"
APP="$BUILD/Courtside.app"
PORTABLE=0
for arg in "$@"; do [[ "$arg" == "--portable" ]] && PORTABLE=1; done
if (( PORTABLE )); then APP="$BUILD/portable/Courtside.app"; fi
PORT="${COURTSIDE_PORT:-4310}"
PYTHON="${COURTSIDE_PYTHON:-$REPO/venv/bin/python}"

if (( ! PORTABLE )) && [[ ! -x "$PYTHON" ]]; then
  echo "No Python at $PYTHON. Create the venv (python3 -m venv venv && venv/bin/pip install -r requirements.txt) or set COURTSIDE_PYTHON." >&2
  exit 1
fi
NODE_DIR=""
if command -v npm >/dev/null; then NODE_DIR="$(dirname "$(command -v npm)")"; fi
GIT_DIR="$(dirname "$(command -v git)")"

echo "Building Courtside.app for $REPO"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

swiftc -O -swift-version 5 -target "$(uname -m)-apple-macos13.0" \
  -framework Cocoa -framework WebKit \
  "$DESKTOP/Courtside.swift" -o "$APP/Contents/MacOS/Courtside"

# Icon
ICONSET="$BUILD/Courtside.iconset"
rm -rf "$ICONSET" && mkdir -p "$ICONSET"
swift "$DESKTOP/make_icon.swift" "$BUILD/icon.png"
for px in 16 32 128 256 512; do
  sips -z $px $px "$BUILD/icon.png" --out "$ICONSET/icon_${px}x${px}.png" >/dev/null
  sips -z $((px * 2)) $((px * 2)) "$BUILD/icon.png" --out "$ICONSET/icon_${px}x${px}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/Courtside.icns"

VERSION="$(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo dev)"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Courtside</string>
  <key>CFBundleDisplayName</key><string>Courtside</string>
  <key>CFBundleIdentifier</key><string>local.courtside.desktop</string>
  <key>CFBundleExecutable</key><string>Courtside</string>
  <key>CFBundleIconFile</key><string>Courtside</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.sports</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppleEventsUsageDescription</key><string>Courtside resizes your browser window to sit beside Pivot while you watch a game.</string>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
$( (( PORTABLE )) && print -r -- "  <key>CourtsidePortable</key><true/>" || print -r -- "  <key>CourtsideRepoPath</key><string>$REPO</string>
  <key>CourtsidePython</key><string>$PYTHON</string>")
  <key>CourtsidePort</key><integer>$PORT</integer>
$( (( PORTABLE )) || print -r -- "  <key>CourtsideExtraPath</key><string>$NODE_DIR:$GIT_DIR</string>")
</dict>
</plist>
PLIST

if (( PORTABLE )); then
  cp "$DESKTOP/bootstrap.sh" "$APP/Contents/Resources/bootstrap.sh"
fi

codesign --force --deep --sign - "$APP" >/dev/null
echo "Built $APP"

if [[ " $* " == *" --install "* ]] && (( ! PORTABLE )); then
  DEST="/Applications"
  [[ -w "$DEST" ]] || DEST="$HOME/Applications"
  mkdir -p "$DEST"
  rm -rf "$DEST/Courtside.app"
  cp -R "$APP" "$DEST/"
  echo "Installed $DEST/Courtside.app"
fi
