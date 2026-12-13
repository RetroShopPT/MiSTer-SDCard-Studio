#!/bin/bash
# Build the public source in a fresh temporary tree. No installation or card access.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
work=$(mktemp -d "${TMPDIR:-/tmp}/Studio321Public.XXXXXXXX")
printf 'Build directory: %s\n' "$work"
mkdir "$work/src"
cp -R ./*.swift ./*.lproj ./Info.plist ./MiSTerSD.xcodeproj ./tools.py ./prepare_rc.py ./Tests ./make-icon.sh ./MiSTer.svg ./XTREME.png ./NativeCore ./NativeRuntime "$work/src/"
/usr/bin/python3 -I -B prepare_rc.py "$work/src"
xcrun clang -O3 -std=c11 -D_DARWIN_C_SOURCE -Wall -Wextra -Werror -arch arm64 -mmacosx-version-min=14.0 -dynamiclib "$work/src/NativeCore/native_transfer.c" -o "$work/src/NativeRuntime/StudioNativeTransfer.dylib"
/usr/bin/codesign --force --sign - "$work/src/NativeRuntime/StudioNativeTransfer.dylib"
/usr/bin/python3 -I -B NativeCore/seal_runtime.py "$work/src"
/usr/bin/python3 -I -B NativeCore/test_native.py "$work/src/NativeRuntime/StudioNativeTransfer.dylib"
/usr/bin/python3 -I -B NativeCore/test_packaged_native.py "$work/src"
(cd "$work/src"; /usr/bin/python3 -B -m unittest discover -s Tests -q)
if [[ -f Tests/SparklePolicy.swift && -f Tests/SparklePolicyChecks.swift ]]; then
  xcrun swiftc -parse-as-library Tests/SparklePolicy.swift Tests/SparklePolicyChecks.swift -o "$work/policy-check"
  "$work/policy-check"
fi
/usr/bin/xcodebuild -quiet -project "$work/src/MiSTerSD.xcodeproj" -scheme MiSTerSD -configuration Debug -destination 'platform=macOS,arch=arm64' -derivedDataPath "$work/Derived" build
app="$work/Derived/Build/Products/Debug/MiSTer SDCard Studio V3.app"
/usr/bin/codesign --verify --deep --strict "$app"
/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$app/Contents/Frameworks/Sparkle.framework/Versions/B/Resources/Info.plist"
printf 'Verified local candidate: %s\n' "$app"

