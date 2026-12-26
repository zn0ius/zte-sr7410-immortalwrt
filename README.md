# 中兴 SR7410 (BE7200 Pro+) ImmortalWrt 25.12.1 Actions 自动构建仓库

基于 [OYang66/zte-sr7410-openwrt](https://github.com/OYang66/zte-sr7410-openwrt) 最新固件（`ZX279133` / 双 `QCN9274` Wi-Fi 7 / NPU+WOE 双向硬卸载 / 1.4 GHz 超频 / 不死 Web U-Boot），仓库结构与插件集合参考 [slippersheepig/GL-MT6000-immortalwrt](https://github.com/slippersheepig/GL-MT6000-immortalwrt)（`P3TERX/Actions-OpenWrt` 风格）。

## 为什么采用「双产物」架构？

`ZTE SR7410`（`ZX279133`）暂未合入上游 `immortalwrt/immortalwrt`，其 **B 槽 `B-root` 分区硬上限为 `53.25 MiB`（`0x3540000`）**：
- `OYang66` 最新的 `V5R31` 底包 `B-root` 已占用 **`51.75 MiB`**，**仅剩 `1.50 MiB` 余量**；
- 而 `GL-MT6000-immortalwrt` 中的全套插件（尤其是 **Docker 全家桶**、**AdGuardHome**、**HomeProxy + sing-box-tiny** 等）压缩后约 **65~95 MiB**，物理上无法直接全部塞进板载闪存。

因此本仓库在 GitHub Actions 中自动产出两份校验完整的产物：

1. **`SR7410-WEB-6B3-<tag>-CUSTOM.bin` 与 `SR7410-WEB-7B4-<tag>-CUSTOM.bin`**
   - 自动拉取 `OYang66/zte-sr7410-openwrt` 最新 Release 并校验官方 SHA-256；
   - 叠加本仓库 `files/` 自定义配置后，使用 `scripts/repack_sr7410_web.py` 重打包 SquashFS（`xz` / `512 KiB` 块）、重算 `B-header` 内外 CRC32 与 `SR74WEB1` 载荷 SHA-256；
   - **严守 `<= 53.25 MiB` 硬门禁**，超限立即失败拦截，绝不生成会溢出的危险固件。
2. **`SR7410-EXTROOT-PLUGINS-<tag>.tar.gz`（全量插件离线扩展包）**
   - 从 `immortalwrt/immortalwrt@openwrt-25.12` + `kenzok8/small` 依据 `.config` 编译 `GL-MT6000-immortalwrt` 的**全部用户态插件**；
   - 自动剔除与 SR7410 定制内核 `6.18.38+ #2260` ABI 不匹配的 `armsr/armv8` `kmod-*` 包并记录在 `skipped-kmods/README.txt`；
   - 在路由器开启 **USB 3.0 Extroot** 后解压执行 `./install-extroot-plugins.sh` 即可离线安装。

---

## 插件清单（完整覆盖 `GL-MT6000-immortalwrt`）

| 分类 | 包含插件（均附中文包） | SR7410 部署说明 |
| --- | --- | --- |
| **去广告** | `adguardhome`、`luci-app-adguardhome`、`luci-i18n-adguardhome-zh-cn` | Extroot 离线包（底包已内置 `adblock-fast`） |
| **代理** | `luci-app-homeproxy`、`luci-i18n-homeproxy-zh-cn`、`sing-box-tiny`（来自 `kenzok8/small`，含 `QUIC`/`UTLS`） | Extroot 离线包（底包已内置 `OpenClash`） |
| **容器** | `docker`、`dockerd`、`docker-compose`、`containerd`、`runc`、`tini`、`luci-app-dockerman`、`luci-i18n-dockerman-zh-cn` | Extroot 离线包（提示：`dockerd` 需内核开启 `CGROUP_*` 及 `veth`/`br-netfilter`，底包内核默认未全部启用时容器服务可能无法启动） |
| **磁盘管理** | `luci-app-diskman`、`luci-i18n-diskman-zh-cn`、`parted`、`blkid`、`btrfs-progs`、`dosfstools`、`exfat-fsck`、`exfat-mkfs`、`smartmontools` | Extroot 离线包（`exfat`/`ntfs3`/`ext4` 驱动已在底包对齐 `#2260`） |
| **定时重启** | `luci-app-autoreboot`、`luci-i18n-autoreboot-zh-cn` | Extroot 离线包（轻量，支持 `light` 档） |
| **文件共享** | `ksmbd-server`、`luci-app-ksmbd`、`luci-i18n-ksmbd-zh-cn`、`wsdd2`、`vsftpd`、`luci-app-vsftpd`、`luci-i18n-vsftpd-zh-cn` | `ksmbd`/`vsftpd` 底包已有，本包补齐中文与 `wsdd2` |
| **网络工具** | `etherwake`、`luci-app-wol`、`luci-i18n-wol-zh-cn`、`miniupnpd-nftables`、`luci-app-upnp`、`luci-i18n-upnp-zh-cn`、`ttyd`、`zerotier`、`luci-app-zerotier`、`luci-i18n-zerotier-zh-cn` | Extroot 离线包（`wol`/`upnp`/`ttyd` 支持 `light` 档） |
| **系统与主题** | `luci-theme-argon`、`luci-i18n-argon-config-zh-cn`、`luci-app-package-manager`、`luci-i18n-package-manager-zh-cn`、`luci-app-firewall`、`luci-i18n-firewall-zh-cn`、`luci-i18n-base-zh-cn`、`luci-compat`、`curl`、`unzip`、`ca-certificates`、`flock` | 底包已内置核心项，其余随离线包补齐 |
| **内核模块** | `kmod-fs-btrfs`、`kmod-br-netfilter`、`kmod-veth`、`kmod-nf-ipvs` 等 | 受 `ZX279133 6.18.38+ #2260` 内核 ABI 限制，由打包脚本自动隔离不混装 |

完整机器可读清单见 [plugins-manifest.json](plugins-manifest.json)。

---

## 目录结构

```text
.
├── .github/workflows/
│   ├── openwrt-builder.yml     # 主构建：重打包 Web 6B3/7B4 + 编译 Extroot 全量插件包 + 发布 Release
│   ├── update-checker.yml      # 检测上游 OYang66 新 Release 与 ImmortalWrt 更新
│   └── cf.yml                  # 交互式 menuconfig 配置生成（参考 GL-MT6000-immortalwrt）
├── scripts/
│   ├── repack_sr7410_web.py    # SR74WEB1 校验 / 拆包 / Overlay 叠加 / 重打包（严守 53.25 MiB）
│   ├── build_extroot_bundle.sh # 打包 .apk 并隔离不兼容 kmod-*
│   └── install-extroot-plugins.sh # 路由器端 USB Extroot 一键离线安装脚本
├── files/
│   └── etc/uci-defaults/
│       └── 99-custom-defaults  # 自定义首启配置（默认保持 OYang66 优化不变）
├── .config                     # 完整参考 GL-MT6000-immortalwrt 插件选择（armsr/armv8 构建用户态）
├── diy-part1.sh                # Feeds 定制（引入 kenzok8/small）
├── diy-part2.sh                # 默认 192.168.5.1 / SR7410 / Argon 中文主题 + 替换 HomeProxy/sing-box
└── plugins-manifest.json       # 全量插件分类清单
```

---

## 推送到 GitHub 并触发构建

1. 在 GitHub 新建一个空仓库（例如 `zte-sr7410-immortalwrt`）。
2. 在本目录执行：
   ```bash
   git remote add origin https://github.com/<你的用户名>/zte-sr7410-immortalwrt.git
   git branch -M main
   git push -u origin main
   ```
3. 打开 GitHub 仓库 → **Actions** → **SR7410 ImmortalWrt Builder** → **Run workflow**。
4. 构建完成后，在 **Releases** 页面下载对应版本的固件和插件包（按 `SHA256SUMS.txt` 校验）。

*(如需自动跟随上游更新构建，取消 `.github/workflows/update-checker.yml` 中 `schedule` 的注释即可。)*

---

## 默认信息与刷机提醒

- **管理地址**：`http://192.168.5.1`（或 `http://sr7410.lan`）
- **默认账号 / 密码**：`root` / `Sr7410#Owrt2026`（请尽快修改）
- **默认 Wi-Fi / 密码**：`SR7410-5G` & `SR7410-2.4G` / `Sr7410#2026`
- **严禁跨版本刷写**：原厂 `V1.0.0.6B3.8000` 只刷 `6B3` 包，`V1.0.0.7B4.8000` 只刷 `7B4` 包。
- **冷启动建议**：首次通过不死 Web U-Boot 刷完等待 2~3 分钟后，建议拔电静置 5 秒再冷启一次，确保双频 Wi-Fi 7 芯片完整初始化。

### 在路由器上安装全量插件（Extroot）

1. 在 LuCI **服务 → USB 3.0 存储与文件共享** 插入 U 盘并开启 **Extroot 双模式扩容**。
2. 将 `SR7410-EXTROOT-PLUGINS-<tag>.tar.gz` 上传到路由器 U 盘（如 `/mnt/sda2/` 或 `/tmp/`）：
   ```sh
   mkdir -p /mnt/extroot-plugins
   tar -xzf SR7410-EXTROOT-PLUGINS-*.tar.gz -C /mnt/extroot-plugins
   cd /mnt/extroot-plugins
   sh install-extroot-plugins.sh all    # 安装全量插件（或 light 只装轻量插件）
   ```

---

## 致谢与许可

- 底包与硬件驱动：[OYang66/zte-sr7410-openwrt](https://github.com/OYang66/zte-sr7410-openwrt)
- 工作流与插件集合参考：[slippersheepig/GL-MT6000-immortalwrt](https://github.com/slippersheepig/GL-MT6000-immortalwrt)（基于 [P3TERX/Actions-OpenWrt](https://github.com/P3TERX/Actions-OpenWrt)）
- 代理源：[kenzok8/small](https://github.com/kenzok8/small)
- 本仓库脚本与配置采用 [MIT License](LICENSE)。刷机与安装第三方插件风险自担。
