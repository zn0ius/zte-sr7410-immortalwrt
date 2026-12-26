#!/bin/bash
#
# Reference: https://github.com/slippersheepig/GL-MT6000-immortalwrt
# File name: diy-part1.sh
# Description: OpenWrt/ImmortalWrt DIY script part 1 (Before feeds update)
#

set -euo pipefail

# HomeProxy and sing-box-tiny are tracked together in kenzok8/small.
if [ -f feeds.conf.default ]; then
  grep -q '^src-git small https://github.com/kenzok8/small$' feeds.conf.default \
    || echo 'src-git small https://github.com/kenzok8/small' >> feeds.conf.default
else
  echo 'src-git small https://github.com/kenzok8/small' >> feeds.conf.default
fi

# Optional extra feeds (uncomment if needed):
# echo 'src-git helloworld https://github.com/fw876/helloworld' >> feeds.conf.default
# echo 'src-git passwall https://github.com/xiaorouji/openwrt-passwall' >> feeds.conf.default
