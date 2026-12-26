#!/bin/bash
# Collects compiled ImmortalWrt 25.12 .apk packages into a USB Extroot offline
# bundle for ZTE SR7410, separating ABI-incompatible kmod-* packages cleanly.
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "Usage: $0 <openwrt-bin-packages-dir> <output-tar-gz>" >&2
  exit 64
fi

PKG_ROOT=$(realpath "$1")
OUT_TAR=$(realpath -m "$2")
REPO=$(cd "$(dirname "$0")/.." && pwd)
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$STAGE/apks" "$STAGE/skipped-kmods"

# Copy all userspace .apk (and .ipk if any) packages; quarantine kmod-* separately
# because armsr/armv8 kmods do NOT match SR7410's custom ZX279133 6.18.38+ kernel ABI.
COUNT=0
KMOD_COUNT=0
while IFS= read -r -d '' pkg; do
  base=$(basename "$pkg")
  case "$base" in
    kmod-*.apk|kmod-*.ipk)
      echo "$base" >> "$STAGE/skipped-kmods/README.txt"
      KMOD_COUNT=$((KMOD_COUNT + 1))
      ;;
    *)
      cp -f "$pkg" "$STAGE/apks/$base"
      COUNT=$((COUNT + 1))
      ;;
  esac
done < <(find "$PKG_ROOT" -type f \( -name '*.apk' -o -name '*.ipk' \) -print0)

cp -f "$REPO/scripts/install-extroot-plugins.sh" "$STAGE/install-extroot-plugins.sh"
chmod 0755 "$STAGE/install-extroot-plugins.sh"
cp -f "$REPO/plugins-manifest.json" "$STAGE/plugins-manifest.json"

cat > "$STAGE/BUNDLE-INFO.txt" <<EOF
SR7410 Extroot Offline Plugins Bundle
Reference plugin set: https://github.com/slippersheepig/GL-MT6000-immortalwrt
Base firmware:        https://github.com/OYang66/zte-sr7410-openwrt
Userspace packages:   ${COUNT}
Quarantined kmods:    ${KMOD_COUNT} (excluded due to ZX279133 6.18.38+ kernel ABI)
Build time (UTC):     $(date -u +"%Y-%m-%dT%H:%M:%SZ")
EOF

mkdir -p "$(dirname "$OUT_TAR")"
tar -C "$STAGE" -czf "$OUT_TAR" .
echo "Created $OUT_TAR ($COUNT userspace packages, $KMOD_COUNT kmods documented as excluded)"
