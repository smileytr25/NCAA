#!/bin/bash
# Build the Courtside TV app and Pivot overlay (tv/pivot-overlay.apk) without Gradle.
#   brew install openjdk android-commandlinetools
#   sdkmanager "build-tools;34.0.0" "platforms;android-34"
# The APK is checked in, so Courtside can install it on a TV without these tools; rebuild only after changing tv/.
set -euo pipefail
cd "$(dirname "$0")"
SDK="${ANDROID_HOME:-/opt/homebrew/share/android-commandlinetools}"
TOOLS="$SDK/build-tools/34.0.0"
PLATFORM="$SDK/platforms/android-34/android.jar"
export JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk/libexec/openjdk.jdk/Contents/Home}"
export PATH="$JAVA_HOME/bin:$PATH"
KEYSTORE="../.local/tv-pivot.keystore"
OUT=build
rm -rf "$OUT" && mkdir -p "$OUT/classes"

if [ ! -f "$KEYSTORE" ]; then
    mkdir -p ../.local
    keytool -genkeypair -keystore "$KEYSTORE" -storepass courtside -keypass courtside -alias pivot \
        -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Courtside Pivot" >/dev/null
fi
"$TOOLS/aapt2" compile --dir res -o "$OUT/res.zip"  # res/drawable-xhdpi: from make_art.swift
"$TOOLS/aapt2" link --manifest AndroidManifest.xml -I "$PLATFORM" -R "$OUT/res.zip" --auto-add-overlay -A assets -o "$OUT/base.apk"  # assets: splash.html
javac --release 11 -classpath "$PLATFORM" -d "$OUT/classes" $(find src -name '*.java') 2>&1 | grep -v "^warning\|^1 warning" || true
"$TOOLS/d8" --release --min-api 26 --lib "$PLATFORM" --output "$OUT" $(find "$OUT/classes" -name '*.class')
(cd "$OUT" && zip -q base.apk classes.dex)
"$TOOLS/zipalign" -f 4 "$OUT/base.apk" "$OUT/aligned.apk"
"$TOOLS/apksigner" sign --ks "$KEYSTORE" --ks-pass pass:courtside --key-pass pass:courtside --out pivot-overlay.apk "$OUT/aligned.apk"
rm -f pivot-overlay.apk.idsig
echo "built tv/pivot-overlay.apk ($(wc -c < pivot-overlay.apk) bytes)"
