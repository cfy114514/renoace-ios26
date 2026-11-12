# STAGE24 — 社区 PCLM10 同步、Windows 打包与本机 XNU USB 验证

日期：2026-11-12。设备：OPPO Reno Ace PCLM10 / OP4A89 / project 19081。

## 当前结论

已按用户指定，转到社区 `shmilylee409-a11y/UniXNU-pclm10` 的既有适配上继续复现。本次在连接的手机上临时刷入社区内核探针，实际观察到 **XNU 8796 启动、单核 SGI1 验证、Qualcomm USB CDC-ACM 枚举及带 CRC 的 HELLO OK 应答**。随后返回 fastboot、恢复原 boot，YAAP Android 15 完成启动；boot / recovery / dtbo / vbmeta 四个分区哈希均与新备份一致。

这不是完整 iOS 开机。探针没有 ramdisk / iOS 用户态，明确停在 `IOFindBSDRoot: specified root memory device, md0, has not been configured`。这定位了当前启动停点，不能将 USB 通或内核线程建立视为 SpringBoard 已运行。

## 上游版本及路线边界

| 来源 | 本次固定版本 | 用途 |
|---|---|---|
| 根仓库 `cfy114514/renoace-ios26` | `b8819d9` | 快进同步既有研究线与 STAGE15–23 |
| 社区 `shmilylee409-a11y/UniXNU-pclm10` | `4e9214d6571c670d73e73478fbfb4cf58624d0e8` | 当前 PCLM10 复现基线 |
| `UniXNU/UniXNU` | `95ad78129203442c3c14c02336303adbddf8d0a3` | 社区 sweet-16k 流程固定的框架 |
| `dipa-studio/ios-sweet` | `45263bee51df4a0f55cdf9c649af886399488ddb` | 缺失的 `tools/adt.py` 及其 LICENSE |

社区作者的实际运行记录对应 `sweet-16k.yml`、iOS **16.7.16 / 20H392 / XNU 8796**；该仓库普通 `pclm10_defconfig` 的默认目标却是 iPadOS 17.7.11。后者的配置检查通过，不证明前者已在本机重新编译。此前的 iOS 26 固定框架 `a8b90c0` 保留，未混用 ABI 或静默换成主线。

另外已获取并检查框架主线 `2b545eae50733c62a18f175214c34e7122f82422`、zeta 主线 `eb489285a1d9153872f00c93ebb519a269b249b5`、Aloha 主线 `cf5dcae4d15ee9e01faae69e03a2a279bf97e832`；这些是此次观察值，不是已验证设备配置的替代版本。完整绑定见根目录 `sources.lock.json`。

社区作者已记录另一台设备上的 SpringBoard、S3706 触控、八核、独立 UFS 根、背光、电池、振动和 USB 等进展。尤其 GENI SE17 受 TZ 限制时的 GPIO55/56 I²C 回退已有实现，不能继续按旧研究线“完全没有 S3706 驱动”的缺口重复开发。本机本轮只验证下面的内核与 USB 检查点，未验证这些其余功能。

根仓库同步前两处未提交的旧 P11 修改仍保存在 stash `renoace-before-upstream-sync-20261112-preserved-local-p11`，原始补丁另存 `local-device/upstream-sync-20261112T214255/local-p11-before-sync.patch`，未覆盖上游更新。

## 本地改动及离线验证

- `community-portable-build.patch` 保存对社区 `scripts/build-sweet-boot.py` 的最小修改：缺少 macOS `hdiutil` 时使用 PyFatFS 建 FAT32；ADT 子进程使用当前 Python；Android v1/v2 boot ID 将零长度 recovery DTBO / DTB 的长度字段也计入摘要。
- 依赖固定在 `community-build-requirements.txt`，安装到 `out/tools/community-fat32`，未修改系统 Python。`setuptools==80.9.0` 用于满足 PyFilesystem 的 `pkg_resources` 依赖。
- `adt.py` 原文件 SHA-256 为 `ebb7a858835fc7acf5da1e543a05b9561e70c6fd4f9328f4d52c009465573bdd`，文件和上游 LICENSE 均保存在 `out/community-pclm10/ios-sweet-45263bee`。
- 回归测试覆盖零长度 boot ID 及真实 FAT32 文件往返，包括可选 ramdisk。根仓库单元测试最终 44 项：43 通过，1 项因无 Linux NDK 跳过。最终日志见 `out/analysis/upstream-sync-20261112/unit-tests-final.log`，旧的 `unit-tests.log` 是修正前失败记录，不能混用。
- 社区固定框架的 `defconfig` / `status --json` 通过，板级 porting record 检查 13 个结构化区域通过；这不是完整本地内核编译。
- 原 iOS 26 CI 准备脚本的设备补丁哈希常量陈旧，已按当前文件及 Git blob 修正为 `b971f39f86c44ea65f6c5f3e546764744bff51eb0dd3c9622f29592469f0ec8c`。45 文件暂存复核通过，完整补丁模块摘要仍为 `12bd1cd12611540e4ad5f046ba1ec1f18f9fb5e40046c329230fc561ff0a9ce0`；未改写历史云构建记录。

在干净的社区固定提交上可用 `git apply device/renoace/community-portable-build.patch` 应用补丁（从社区仓库执行时须传入补丁绝对路径）。当前本机已经应用，反向 `--check` 已通过，不应重复应用。

## 实际镜像与输入

公开 CI 产物来自社区仓库，没有下载 Apple IPSW 或 iOS 用户态：

| 输入 | 记录 |
|---|---|
| 内核 Actions run | `43144689220`，API 返回源码提交 `1088bedef03e4325f72809533c6b449bdde303d8` |
| `kernel.development.sweet` SHA-256 | `eeb9535181c786e1ba2f0db4c1a94f9311ddf3ef97856297aec734d5c42da0a1` |
| UEFI Actions run | `42990234376` |
| `boot-uefi-32m.img` SHA-256 | `3fbb3f75b4ba019e447d430d3dca04a1f9c2179aa5459d3038275ee276fee932` |
| 本机探针 | `out/community-pclm10/probe-43144689220/boot-sweet.img` |
| 探针尺寸 / SHA-256 | 80,257,024 字节；`0fd8fd7a38c1432f6e30e52432bc3698c1ff66ab1bdf46b49d06ccd9eff1db20` |

打包保留本机测得的 Android v2 / 4KB 布局及独立 DTB，镜像小于 96MiB boot 分区。九项离线检查全部通过，记录在同目录 `offline-verification.json`；该文件的 `hardware_tested=false` 是刷写前的离线报告，刷写结果另见下节。FAT 时间戳及 ADT 随机种子可能使重打包摘要变化，本记录绑定的是上述实际使用镜像。

实际 boot args：

```text
-v debug=0xc serial=3 cpus=1 keepsyms=1 -enable_kprintf_spam rd=md0 sweetusb=0 qcom-usb-debug=1 qcom-usb-ctl=1 pclm10-autoreset=45 pclm10-panic-reset=8
```

只给 XNU 256MiB owned memory，没有提供 ramdisk，没有设置 `rd=ufsroot0`、`ufsrw=1` 或 `pclm10-split-ios`。未创建、调整或格式化 iOS 分区。

## 本机验证及恢复证据

用户先授权保存备份，再明确授权临时刷入测试。自动审批最初拒绝刷写，在补充授权后执行；这不是未授权绕过。先校验备份与当前分区、解锁状态及 boot 分区大小，再临时写入探针。

原始证据：`local-device/community-probe-20261112T141246Z/`。

| 观察 | 结果 |
|---|---|
| 内核版本 | `Darwin Kernel Version 22.6.0`，`xnu-8796.141.3` |
| CPU | `1/1 CPUs initialized, SGI1 verified`；本次仅 `cpus=1` |
| USB | `QCOM USB ACTIVE (CDC-ACM up)`，Windows `COM9` |
| 控制协议 | `HELLO OK`，`control=1`，经社区解析器完成帧及 CRC 检查 |
| 后续控制 | 发送一次带会话与序号的 REBOOT；未捕获 REBOOT 应答，因此不单独宣称命令确认成功 |
| 根设备停点 | `md0 ... has not been configured`，没有用户态或 SpringBoard |
| 回退 | 随后观察到 fastboot，写回已备份原 boot，YAAP `sys.boot_completed=1` |
| 分区一致性 | boot / recovery / dtbo / vbmeta 四项全部匹配 |

控制请求后返回 fastboot 也可能受 panic 8 秒重置影响；本轮只确认 HELLO 往返，不能仅凭返回 fastboot 证明 REBOOT 命令执行链。

原始串口数据 10,985 字节，SHA-256 `3b6a4edf06d16ab6148b280e33ffdf566957b51bc657f8022014c545eda19ef2`；`result.json` SHA-256 `7c543e8a17802360fcb420ed71419e3816abc09408ac193ab0c0cded409ad963`。原始数据留在忽略的本地目录，不加入公开仓库。

本轮新备份为 `local-device/20261112T135742Z`，四个镜像均完成设备端与电脑端摘要比对：

| 分区 | SHA-256 |
|---|---|
| boot | `3c832a01d10b46e22a2b5a7138f224148730674d45cef9a008cbbbe4e5093ed7` |
| recovery | `8c951baaceed969b29877bc9090d5872ecad0df4cb0e13c2c27c111f5c8ae009` |
| dtbo | `256f96396e1b73c82dda8be699abe6a2ffc4a5413cebec010bf6bf09f38f7d67` |
| vbmeta | `77776a8d82e64ecf302f15582742fe9ab1e2a98ddefbd449d9a773969cfd1043` |

## 下一步

先沿已验证的同一社区 iOS 16.7.16 路线补齐匹配 ramdisk / 用户态输入，再做最小 PID 1 检查；不能通过删除 panic 或伪造 md0 把根文件系统缺失掩盖掉。本地尚无匹配用户态，设备也没有社区作者使用的独立 `ios` 分区。此次没有下载 IPSW、重分区或刷入系统根镜像。

完整 iOS、本机触控交互、八核、持久化存储、GPU / Wi-Fi / 音频及休眠仍须各自验证。Windows 原生完整 XNU 编译未验证，WSL 当前启动失败也未在本轮修复。现有临时刷写脚本留在 `out/community-pclm10/run-community-probe.py`，绑定本次镜像与私有备份，不将它包装成通用自动刷机工具。
