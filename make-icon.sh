#!/bin/sh
# Standalone host tool. Its Swift source is deliberately outside Compile Sources.
set -eu
work="$DERIVED_FILE_DIR/SDStudioArtwork"
icons="$work/AppIcon.iconset"
/bin/mkdir -p "$icons" "$TARGET_BUILD_DIR/$UNLOCALIZED_RESOURCES_FOLDER_PATH"
/usr/bin/xcrun --sdk macosx swiftc -swift-version 5 -module-cache-path "$work/ModuleCache" "$SRCROOT/Icon.swift" -o "$work/RenderIcon"
"$work/RenderIcon" "$icons"
/usr/bin/iconutil -c icns "$icons" -o "$SCRIPT_OUTPUT_FILE_0"
