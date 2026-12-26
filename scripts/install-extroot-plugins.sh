#!/bin/sh
# Run this script ON the ZTE SR7410 router (ImmortalWrt 25.12.1) AFTER enabling
# USB 3.0 Extroot in LuCI (服务 -> USB 3.0 存储与文件共享).
# Installs the userspace plugins from slippersheepig/GL-MT6000-immortalwrt
# without modifying kernel modules, NPU/WOE drivers, or Web U-Boot.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
APK_DIR="$SCRIPT_DIR/apks"

[ "$(id -u)" = 0 ] || { echo "Please run as root" >&2; exit 1; }
[ "$(uname -m)" = "aarch64" ] || { echo "Only aarch64 SR7410 is supported" >&2; exit 1; }
[ -d "$APK_DIR" ] || { echo "Missing $APK_DIR" >&2; exit 1; }

# Warn if /overlay is still small onboard flash (< 100 MiB).
AVAIL_KB=$(df -k /overlay | awk 'END {print $4}')
case "$AVAIL_KB" in ''|*[!0-9]*) AVAIL_KB=0 ;; esac
if [ "$AVAIL_KB" -lt 102400 ]; then
  echo "WARNING: /overlay only has $((AVAIL_KB / 1024)) MiB free." >&2
  echo "Please enable USB 3.0 Extroot first before installing full Docker/AdGuardHome plugins." >&2
  if [ "${FORCE_SMALL_OVERLAY:-0}" != "1" ]; then
    echo "Aborting (set FORCE_SMALL_OVERLAY=1 to override for lightweight packages only)." >&2
    exit 1
  fi
fi

# Target plugin groups matching slippersheepig/GL-MT6000-immortalwrt
PROFILE="${1:-all}"
case "$PROFILE" in
  light)
    PATTERNS="luci-app-autoreboot luci-i18n-autoreboot-zh-cn luci-app-wol luci-i18n-wol-zh-cn etherwake luci-app-upnp luci-i18n-upnp-zh-cn miniupnpd-nftables luci-i18n-argon-config-zh-cn luci-i18n-ksmbd-zh-cn luci-i18n-vsftpd-zh-cn ttyd"
    ;;
  all)
    PATTERNS="adguardhome luci-app-adguardhome luci-i18n-adguardhome-zh-cn luci-app-autoreboot luci-i18n-autoreboot-zh-cn luci-app-diskman luci-i18n-diskman-zh-cn parted blkid btrfs-progs dosfstools exfat-fsck exfat-mkfs smartmontools docker dockerd docker-compose containerd runc tini luci-app-dockerman luci-i18n-dockerman-zh-cn luci-app-homeproxy luci-i18n-homeproxy-zh-cn sing-box-tiny ksmbd-server luci-app-ksmbd luci-i18n-ksmbd-zh-cn wsdd2 vsftpd luci-app-vsftpd luci-i18n-vsftpd-zh-cn etherwake luci-app-wol luci-i18n-wol-zh-cn zerotier luci-app-zerotier luci-i18n-zerotier-zh-cn miniupnpd-nftables luci-app-upnp luci-i18n-upnp-zh-cn ttyd luci-i18n-argon-config-zh-cn unzip"
    ;;
  *)
    echo "Usage: $0 [all|light]" >&2
    exit 64
    ;;
esac

command -v apk >/dev/null 2>&1 || { echo "apk package manager not found (ImmortalWrt 25.12 required)" >&2; exit 1; }

SELECTED=""
for p in $PATTERNS; do
  for f in "$APK_DIR"/${p}_*.apk "$APK_DIR"/${p}-*.apk; do
    [ -f "$f" ] && SELECTED="$SELECTED $f"
  done
done

if [ -z "$SELECTED" ]; then
  echo "No matching .apk files found in $APK_DIR" >&2
  exit 1
fi

echo "Installing profile '$PROFILE' from $APK_DIR ..."
echo "NOTE: Kernel modules (kmod-*) are intentionally NOT replaced to protect ZX279133 6.18.38+ ABI."
# shellcheck disable=SC2086
apk add --allow-untrusted $SELECTED || {
  echo "Some packages could not be installed offline (check dependencies/kmods/conflicts above)." >&2
  exit 1
}

echo "Done! Refresh LuCI (http://192.168.5.1) to see newly installed plugins."
echo "NOTE: Docker/AdGuardHome/HomeProxy consume CPU/RAM/DNS; disable unused services when benchmarking NPU offload."
