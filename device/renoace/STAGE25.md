# STAGE25 — iOS 16 用户态与 userdata 根镜像

日期：2026-11-12。承接 [STAGE24](STAGE24.md) 的本机 XNU/USB 验证。
目标仍是真实 SpringBoard/UI 启动；固件下载、镜像打包或 USB HELLO 都不能代替这一结果。

## 授权与写入范围

用户已分别授权备份、临时 boot 刷写与恢复、下载 Apple IPSW，并在本阶段明确说：
“不用保留手机数据，请随意地对待它。”因此可以覆盖 userdata。

本轮采用已有 GPT 的 `userdata` 分区承载 HFS+ 根，启动参数为
`rd=ufsroot0 ufsroot=userdata ufsrw=1 rootrw=1 ufscache=1`。
不需要社区作者的双启动分区方案，也不设置 `pclm10-split-ios`。
覆盖后恢复 YAAP 需要重新格式化 Android 数据分区；原 boot 备份不是用户数据备份。

刷写前新增 `local-device/calibration-before-ios-20261112/`，保存 persist、modemst1、
modemst2、fsg、fsc、oppodycnvbk、oppostanvbk，七项电脑/设备 SHA-256 全部一致。
原 boot/recovery/dtbo/vbmeta 备份仍为 `local-device/20261112T135742Z`。
私有分区副本、Apple 固件和根镜像均留在忽略目录，不加入公开仓库。

## 实际 Apple 输入

从 Apple CDN 获取 iPhone X iOS 16.7.16 / 20H392 IPSW，6,171,035,648 字节。
下载工具与独立 Python 分别确认 SHA-256：
`ece1194f7e233e9109c5790a8d23a4564a10a254e15ec5b09978a343265568fb`。
BuildManifest 已确认 iPhone10,3 的 D22AP erase identity、版本与构建号。

输入位于 `out/community-pclm10/ios16-inputs/extracted/`，提取时逐文件检查 ZIP CRC。

| 输入 | SHA-256 |
|---|---|
| OS.dmg | `80f426d5b8fca8552f95be427434f1911dbb4c2c6d28aad94f2426ddd0c92483` |
| SystemOS.dmg | `9cd738f3b0169055549df84ad6d8d13e50a2da39af618ce0522ca4e06df86849` |
| AppOS.dmg | `391f2df322c3172b021b2874f6da5c3e78b70b3df8f502e1a4af2b1d715c4608` |
| d22ap.adt | `9e670987c80493bd69aba7be62e3179c04663324d9249b0973675baac175dbf1` |

真实 APFS OS 与 SystemOS 已只读挂载，观察到 `/sbin/launchd`、SpringBoard 和 arm64
dyld shared caches。launchd SHA-256 为
`12370e5ee35bf28ae479b6c4b4455f4f4693ab803e37c5eb3032537c18cac61c`。
这解决了 STAGE24 当时的“本地没有匹配用户态”输入缺口，尚不证明实机用户态启动。

## Windows 上的 HFS+ 构建

`references/ios-sweet` 固定在 `45263bee51df4a0f55cdf9c649af886399488ddb`。
复用其 `tools/mkiosroot.sh` 和社区 `scripts/sweet/sweet-root-tweaks.py`。
Docker Desktop 的运行内核不含 HFS+，故 `rootfs-builder/Dockerfile` 提供
Ubuntu 5.15.0-203 来宾、virtme-ng 1.42、QEMU TCG 与 apfs-fuse。
apfs-fuse 固定在 `66b86bd525e8cb90f9012543be89b1f092b75cf3`。

来宾只获得工作目录和固件文件，不映射手机 USB、主机原始磁盘或 Windows 分区。
HFS+ 小镜像测试实际验证硬链接、符号链接、UID 501 与 fsck，生成
`guest-smoke.passed`；初次来宾缺少设备管理和关机工具，退出码不成功，随后已补齐依赖。

先在原生容器中建立 16 GiB HFS+ 镜像，再以 virtme `--blk-disk iosroot=镜像路径`
仅映射为来宾 `/dev/vda`。最初通过 9p 文件反复格式化过慢，已停止来宾并将不完整文件
另存为 `.incomplete-9p.img`，未拿它刷机。原生格式化耗时约 62 秒，并通过只读 fsck。
`rootfs-builder/mkiosroot-block.patch` 为上游复制脚本增加已预格式化块设备支持，保留
常规文件的拒绝覆盖规则；块设备必须先通过 HFS+/iOSRoot 标签检查。

`rootfs-builder/build-root.sh` 还确认 `/dev/vda` 确为 16 GiB，再填充系统、应用社区启动配置，并校验真实 launchd
摘要、SystemVersion、SpringBoard、dyld 硬链接、logd 所有者以及 mobile 设置。
只有最终只读 fsck 成功后才打印 `ROOTFS_VALIDATION_OK`。
Windows 参考源码的 CRLF 在执行时转换，不改变固定上游源码逻辑。

2026-11-13 完成根镜像内容断言、干净卸载与最终只读 fsck，来宾退出码 0，
打印 `ROOTFS_CONTENTS_OK` 和 `ROOTFS_VALIDATION_OK`。
16 GiB 原始镜像 SHA-256 为
`a29b3b4ee7f367d414e8ae81bdf5dbaa0ff2ce2fbd2af4b06b67393bbe581e0f`。
日志：`out/community-pclm10/ios16-inputs/rootfs-validation.log`。

最初复制阶段已通过 fsck，但运行中调整包装脚本导致返回后续行位置不正确，退出 126。
保留已复制内容，使用 `--finish-existing` 完成配置和全部断言；没有将失败阶段的输出直接刷机。
root 专用包装器导出 `sudo` 函数，复用已经检查的 root 权限，避免 TCG 下逐文件重复提权。

本机 Platform Tools 37.0.1 的 Windows fastboot 为 PE x86/32 位。
直接读取 16 GiB 原始镜像时在传输开始前抛出 `std::bad_alloc`，未执行重启。
失败日志：`local-device/ios16-root-flash-20261112T162144Z/fastboot-flash.log`。
`rootfs-builder/prepare-sparse.py` 保留 Android 官方 libsparse 转换路径，先检查小样本往返，
再转换、还原并比较全部分段。Windows 共享目录和 Docker 内部暂存均耗时过长，
本机实际刷入改为顺序读取已验证的原始镜像，直接生成并立即刷写每个 Android sparse 分段。
每段含前后 DONT_CARE 与一个 RAW chunk，逻辑范围为完整 16 GiB，实际文件小于 256 MiB。

2026-11-13，全部 65 段实际执行 `fastboot -S 256M flash userdata` 成功，
总计写入 17,179,869,184 字节。刷写时累计的源数据 SHA-256 与上述根镜像一致。
证据：`local-device/ios16-direct-flash-20261112T164357Z/`，含逐段日志、进度与最终结果。
随后 `fastboot reboot` 成功，开始首次完整根的用户态启动。
实际刷入成功不等于 SpringBoard/UI 已经启动，用户态结果另行记录。

## 完整启动候选

`out/community-pclm10/ios16-userdata-43144689220/boot-sweet.img`：
80,257,024 字节，SHA-256
`c3850e52fb703a6fa496a86023d833cfa9f4ed8480ffe12f5e7f8f971ad11f0e`。
内核、UEFI 与 STAGE24 实测输入相同；新增真实 D22AP `/product` 属性，逐项比较了
过滤 name/phandle/标记属性后的 61 项内容。

候选使用 `cpus=8`、`pclm10-ram-mb=2816`、768 MiB 初始 owned memory、
`qcom-usb-debug=1 qcom-usb-ctl=1 sweetusb=0`、用户态启动参数，以及
900 秒自动回退和 15 秒 panic 回退。
扩展内存顶端 `0x174800000` 低于 panic 保留区 `0x17e000000`。
八核与多 GiB 内存现已由本机下面的硬件检查补充验证。

`offline-verification.json` 确认 Android v2 摘要/边界、实测 DTB、UEFI、FAT 往返、
CI 内核、Apple 属性、内存边界、userdata 选择、分区 splitter 缺席和回退参数。
该离线报告的 `hardware_tested=false` 是打包后的历史状态；本机新实测另见下节。
离线校验与硬件内核验证均不等于完整用户态启动。

## 本机八核、内存和 UFS 检查

根镜像复制期间，刷入上述候选启动包，先验证完整硬件配置。
证据分别保存在 `local-device/ios16-firstboot-20261112T153502Z/` 和
`local-device/ios16-firstboot-20261112T153627Z/`。

- `SWEET CPU: 8/8 CPUs initialized, SGI1 verified`，八次 CPU_ON/SGI1 均成功。
- `vm_page_bootstrap: 176856 free pages, 3368 wired pages`，合计 180224 个 16 KiB 页，正好 2816 MiB。
- 最初观察器的 6 秒 HELLO 等待过短，已改为 45 秒；重新连接后 CRC 校验的 HELLO 与多次 STATUS 成功。
- UFS 根设备 `ufsroot0` 注册成功，HFS 探测重复报告旧 userdata 的未知卷签名 `2c11`。
  此时未刷入 HFS 根，挂载失败符合预期，不是 iOS 用户态已经启动。
- 通过带会话序号的 USB REBOOT 请求后观察到 fastboot；仍未捕获 REBOOT ACK，不将 ACK 成功计入证明。

两份原始内核串口 SHA-256 依次为
`3c5d18e18c161ffdaae3dbc0f37bf4ddb0caf89c6810a7fae67398bcedb7b24d` 和
`0c98335576e95a0434edd8eafebcd806212809d333116950b90a597b7ccbdf4f`。
此阶段手机回到 fastboot，当前 boot 为 iOS 候选；没有自动恢复 YAAP。
随后按用户已明确授予的清空数据权限覆盖 userdata，完整根刷入结果见上节。

## 分区事实与选择依据

只读 GPT/CRC 检查记录在 `local-device/ios16-storage-preflight-20261112/`。
userdata 为 LUN0 sda15，LBA 1675323..61460474，4 KiB 块，共 244,879,982,592 字节。
当前没有 `ios` 分区，原 `/data` ext4 含 `stable_inodes`、fscrypt、casefold。
容器内仅对临时合成 ext4 文件测试：stable_inodes 阻止缩容，无该标记的对照文件可缩。
日志为 `out/community-pclm10/ios16-inputs/stable-inodes-shrink-test.log`。
因此先前“直接截断 userdata 尾部”的社区分区器不适合无损保留本机数据。
用户现已允许清空数据，采用原 userdata 根路径可直接避免 GPT 变更。


## 2026-11-13：用户确认 UI 启动

成功启动镜像为 `out/community-pclm10/ios16-network-identity-43144689220/boot-sweet.img`，
80,257,024 字节，SHA-256
`f3967de852c8e34f87910afa80719a4c9aba904c62bb0fc11e23e02865235a93`。
保留该文件作为 GPU/无线迭代的回退基线。内核、UEFI 和 Android DTB 未改变，
根镜像已实测以 HFS+ 读写挂载。用户在本聊天明确确认已经进入 UI。
证据：`local-device/ios16-firstboot-20261112T173201Z/xnu-usb-console.bin`。

启动卡点是 lsd 在生成内建应用安装会话 ID 时调用 MobileGestalt UniqueDeviceID，
后者缺少 `/chosen/mac-address-wifi0` 后等待尚不存在的 IONetworkController。
Apple ADT 加入 wifi0/bluetooth0 两个原始 6 字节属性后，用户确认 UI 启动。
地址由私有设备种子确定性生成，设置为本地管理单播地址；它们不是出厂校准地址，
不表示 Wi-Fi 或蓝牙驱动已经工作。版本化 portable-build 补丁和构建 CLI
新增必须显式传入的 `--identity-seed`，避免新构建重新引入此卡点；不公开真机序列号。

当前仍使用 CPU framebuffer，日志匹配 IOAcceleratorES 为 0。
用户已将后续目标扩展到 GPU 加速、Wi-Fi、蓝牙与接近原生的使用体验。
UI 启动为用户实机确认；长时间稳定性、GPU 提交、无线扫描关联与蓝牙配对需分别实测。
