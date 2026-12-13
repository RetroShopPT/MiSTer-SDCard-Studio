#!/bin/sh
# Use the original MiSTer SVG and the same generation-specific artwork.
set -eu
work="$DERIVED_FILE_DIR/SDStudioArtwork"
icons="$work/AppIcon.iconset"
mkdir -p "$icons" "$TARGET_BUILD_DIR/$UNLOCALIZED_RESOURCES_FOLDER_PATH"
case "$PRODUCT_NAME" in
  *V2*|*2.9*) version=V2 ;;
  *V3*|*3*) version=V3 ;;
  *) echo "Unknown Studio generation: $PRODUCT_NAME" >&2; exit 1 ;;
esac
/usr/bin/xcrun --sdk macosx swiftc -swift-version 5 -module-cache-path "$work/ModuleCache" "$SRCROOT/Icon.swift" -o "$work/RenderIcon"
"$work/RenderIcon" "$icons" "$version" "$SRCROOT/MiSTer.svg"
/usr/bin/iconutil -c icns "$icons" -o "$SCRIPT_OUTPUT_FILE_0"
