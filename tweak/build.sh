#!/usr/bin/env bash
# Cross-compile SFPPrivate.dylib (armv7, iOS 5.1.1+) and package a legacy-Cydia-compatible
# gzip-compressed .deb for iOS 5.1.1, 6.1.6 & iOS 8.4.1 jailbroken devices.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
OUT_DIR="${1:-$PROJECT_ROOT/data/tweak}"

THEOS="${THEOS:-$HOME/theos}"
TOOLCHAIN="$THEOS/toolchain/linux/iphone"
SDK="$THEOS/sdks/iPhoneOS9.3.sdk"
LDID="$THEOS/bin/ldid"

if [ ! -x "$TOOLCHAIN/bin/clang" ]; then
  echo "ERROR: iOS clang toolchain not found at $TOOLCHAIN/bin/clang" >&2
  exit 1
fi
if [ ! -d "$SDK" ]; then
  echo "ERROR: iPhoneOS9.3.sdk not found at $SDK" >&2
  exit 1
fi

export LD_LIBRARY_PATH="$TOOLCHAIN/compat_lib:$TOOLCHAIN/lib:${LD_LIBRARY_PATH:-}"
export PATH="$TOOLCHAIN/bin:$THEOS/bin:$PATH"

mkdir -p "$OUT_DIR"
BUILD_TMP="$(mktemp -d)"
trap 'rm -rf "$BUILD_TMP"' EXIT

DYLIB_PATH="$OUT_DIR/SFPPrivate.dylib"
PLIST_PATH="$OUT_DIR/SFPPrivate.plist"
DEB_PATH="$OUT_DIR/sfp-private.deb"

echo "[1/3] Compiling SFPPrivate.m -> armv7 iOS 5.1+ dylib..."
"$TOOLCHAIN/bin/clang" \
  -target armv7-apple-ios5.1 \
  -isysroot "$SDK" \
  -B "$TOOLCHAIN/bin" \
  -dynamiclib \
  -fno-objc-arc \
  -ObjC \
  -O2 \
  -fno-optimize-sibling-calls \
  -Wall -Wno-deprecated-declarations \
  -install_name /Library/MobileSubstrate/DynamicLibraries/SFPPrivate.dylib \
  -compatibility_version 1.0.0 \
  -current_version 1.7.0 \
  -framework Foundation \
  -framework UIKit \
  -framework CoreGraphics \
  -framework QuartzCore \
  -framework StoreKit \
  -framework GameKit \
  -o "$DYLIB_PATH" \
  "$SCRIPT_DIR/SFPPrivate.m"

echo "[2/3] Pseudo-signing with ldid..."
"$LDID" -S "$DYLIB_PATH"
cp "$SCRIPT_DIR/SFPPrivate.plist" "$PLIST_PATH"

echo "[3/3] Packaging Cydia Substrate .deb (gzip format for iOS 5.1.1, 6.1.6 & 8.4.1 compatibility)..."
STAGE="$BUILD_TMP/pkg"
mkdir -p "$STAGE/DEBIAN" "$STAGE/Library/MobileSubstrate/DynamicLibraries"
cp "$DYLIB_PATH" "$STAGE/Library/MobileSubstrate/DynamicLibraries/SFPPrivate.dylib"
cp "$PLIST_PATH" "$STAGE/Library/MobileSubstrate/DynamicLibraries/SFPPrivate.plist"
chmod 0755 "$STAGE/Library/MobileSubstrate/DynamicLibraries/SFPPrivate.dylib"
chmod 0644 "$STAGE/Library/MobileSubstrate/DynamicLibraries/SFPPrivate.plist"

cat > "$STAGE/DEBIAN/control" <<'EOF'
Package: com.sfp.private
Name: Sims FreePlay Private Server
Version: 1.7.0
Architecture: iphoneos-arm
Description: Private Login (replaces Game Center), Playtime Store (zero real money), Party Boat neighbors, DataPush Full-DLC unlock, and in-game HUD for The Sims FreePlay v5.26.1 Private Server.
Maintainer: SFP Private Server
Author: SFP Private Server
Section: Tweaks
Depends: mobilesubstrate
EOF

dpkg-deb -Zgzip --root-owner-group -b "$STAGE" "$DEB_PATH"

echo "=== Build complete ==="
ls -lh "$DYLIB_PATH" "$PLIST_PATH" "$DEB_PATH"
file "$DYLIB_PATH"
"$TOOLCHAIN/bin/otool" -L "$DYLIB_PATH"
"$TOOLCHAIN/bin/otool" -l "$DYLIB_PATH" | grep -A3 LC_VERSION_MIN
