# iOS on OPPO Reno Ace — research workspace

## Stage 595 核心内核与安装说明

- [Reno Ace Stage 595 发布说明与内核校验值](device/renoace/RENOACE_STAGE595_RELEASE.md)
- [Stage 595 内核二进制与源码说明](device/renoace/releases/stage595/README.md)
- [Reno Ace 安装说明及跨设备限制](device/renoace/RENOACE_INSTALL.md)

Stage 595 已在一台 PCLM10 / OP4A89 上实机验证；其他型号尚未验证。安装文档说明了当前启动链限制，请勿把内核二进制直接刷入 Android 分区。

2026-11-13：当前采用社区 **`shmilylee409-a11y/UniXNU-pclm10@4e9214d` 的 ios-sweet / iOS 16.7.16 路线**。**用户已在本机确认 SpringBoard/UI 启动**；XNU 8796 八核、2816 MiB、HFS+ 根读写挂载和 USB CDC 日志/控制已经观察到。当前手机运行 iOS，未恢复 YAAP。启动卡点修复、工作镜像哈希及回退基线见 [STAGE25](device/renoace/STAGE25.md)。下一步是 Adreno 640、Wi-Fi、蓝牙；当前显示为软件 framebuffer，硬件加速和无线尚未实测通过，源码接入与待执行构建见 [STAGE26](device/renoace/STAGE26.md)。

此前 iOS 26 实验线的本机实测包括专用 XNU 云编译、正式零基址源码修复，以及 P04–P08 的 MMU、真实异常、早期 C、完整 VM 和 Device 映射。P09 条件读取 DWC3.1 身份与状态，P10 完成纯 SMMU-only GR0 双轮/94 行只读观察并恢复 YAAP。这些历史测试自身未实现 USB 枚举/DMA或完整 iOS；当前 iOS16 启动和 USB 结果属于后续独立路线，不能互相混用证明。

离线验证：P01 实际 ARM64 指令模型17项、XNU 装载布局/ADT/boot_args 校验10项、P03 完整装载模型9项和独立内存操作190项通过。模型与布局检查不等于手机启动证明。

- [研究结论和项目比较](RESEARCH.md)
- [Reno Ace 适配顺序](device/renoace/BRINGUP.md)
- [社区 PCLM10 同步与 Windows 复现记录](device/renoace/STAGE24.md)
- [真实 iOS 16 输入、根镜像与 userdata 安装进度](device/renoace/STAGE25.md)
- [A640 GPU、Wi-Fi 与蓝牙接入进度](device/renoace/STAGE26.md)
- [第二阶段记录与待执行方案](device/renoace/STAGE2.md)
- [P01 实机结果与恢复记录](device/renoace/STAGE3.md)
- [P02 实机日志桥接成功](device/renoace/STAGE4.md)
- [P03 实机入口控制与装载预算记录](device/renoace/STAGE5.md)
- [专用内核云编译成功与 MMU 交接准备](device/renoace/STAGE6.md)
- [P04 实机 MMU 与 arm_init 入口验证](device/renoace/STAGE7.md)
- [P05 实机 BRK 异常与返回验证](device/renoace/STAGE8.md)
- [P06 实机早期 C、设备树与 PE 初始化](device/renoace/STAGE9.md)
- [P07 实机完整 VM 初始化与 RX 恢复](device/renoace/STAGE10.md)
- [P08 实机设备映射与 USB 时钟只读快照](device/renoace/STAGE11.md)
- [P09 实机 DWC3.1 条件只读识别](device/renoace/STAGE12.md)
- [P11 第二次 PE 初始化的离线边界](device/renoace/STAGE13.md)
- [P11 虚拟定时器恢复契约](device/renoace/STAGE14.md)
- [后续 USB 连接方案（尚未执行）](device/renoace/USB_CONNECTION_PLAN.md)
- [Aloha PCLM10 离线移植审计](device/renoace/STAGE16.md)
- [USB EP0 连接契约离线模型](device/renoace/STAGE17.md)
- [reserved-memory / handoff 离线审计](device/renoace/STAGE18.md)
- [iOS 用户态输入离线清点](device/renoace/STAGE19.md)
- [GENI-I²C PIO-only 移植契约](device/renoace/STAGE22.md)
- [UniXNU GENI-I²C / S3706 接入路径](device/renoace/STAGE23.md)
- [UniXNU 驱动缺口离线审计](device/renoace/STAGE20.md)
- [S3706 I²C 协议离线提取](device/renoace/STAGE21.md)
- [实机硬件参数](device/renoace/hardware.json)
- [设备配置](device/renoace/board.toml)
- [源码版本记录](sources.lock.json)

当前社区源位于 `references/community-pclm10`；项目分支为 `codex/renoace-bringup`。
历史 iOS26 框架工作树为 `worktrees/UniXNU-renoace`，其分支为 `codex/renoace-ios26`。
设备配置放在 `device/renoace`，遵循 UniXNU 将单机适配独立于通用框架的结构。

`references/` 保存上游参考源码；`local-device/` 保存原始硬件资料、boot/dtbo/recovery/vbmeta，以及 ABL/XBL、persist/modemst1/modemst2/fsg/fsc 的核验副本。二者及构建输出均已排除出根仓库的版本管理。这仍不是 Android 用户数据备份或所有分区的完整镜像。

重新只读采集：

```powershell
python tools/collect_renoace.py --root --boot-images
```

查看配置（不会启动手机；当前 source checkout 需要显式绑定其 Git worktree）：

```powershell
$src = (Resolve-Path references/UniXNU-ios26).Path
$env:GIT_DIR = Join-Path $src ".git"
$env:GIT_WORK_TREE = $src
python (Join-Path $src "unixnu") defconfig renoace_research_defconfig -D device/renoace --out out/unixnu
python (Join-Path $src "unixnu") status -D device/renoace --out out/unixnu
```

历史 iOS26 研究配置的 `board.example=true` 保留上游构建拒绝机制；不能据此判断当前 iOS16 社区路线未启动，也不要只移除此标志就运行其他设备的启动脚本。
