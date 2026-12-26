#!/bin/bash
#
# Reference: https://github.com/slippersheepig/GL-MT6000-immortalwrt
# File name: diy-part2.sh
# Description: OpenWrt/ImmortalWrt DIY script part 2 (After feeds install)
#

set -euo pipefail

# Keep OYang66/zte-sr7410-openwrt defaults: 192.168.5.1, hostname SR7410, Argon zh-cn theme.
if [ -f package/base-files/files/bin/config_generate ]; then
  sed -i 's/192.168.1.1/192.168.5.1/g' package/base-files/files/bin/config_generate
  sed -i "s/'ImmortalWrt'/'SR7410'/g; s/'OpenWrt'/'SR7410'/g" package/base-files/files/bin/config_generate
fi

if [ -f feeds/luci/collections/luci/Makefile ]; then
  sed -i 's/luci-theme-bootstrap/luci-theme-argon/g' feeds/luci/collections/luci/Makefile
fi

# Replace HomeProxy and sing-box with the maintained kenzok8/small packages
# (same policy as slippersheepig/GL-MT6000-immortalwrt).
if [ -d feeds/small/luci-app-homeproxy ] && [ -d feeds/small/sing-box ]; then
  rm -rf feeds/luci/applications/luci-app-homeproxy feeds/packages/net/sing-box
  cp -a feeds/small/luci-app-homeproxy feeds/luci/applications/luci-app-homeproxy
  cp -a feeds/small/sing-box feeds/packages/net/sing-box
else
  echo "WARNING: kenzok8/small HomeProxy/sing-box not found; keeping upstream feeds version" >&2
fi
