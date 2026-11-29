# OPPO Reno Ace (PCLM10) — Stage 595 内核发布

本目录提供已在一台 OPPO Reno Ace `PCLM10` / `OP4A89`（项目 19081，Qualcomm SM8150 Plus）实机启动验证的 Stage 595 XNU 内核，以及本次内核改动源码。

## 发布文件

- [mach_kernel595](releases/stage595/mach_kernel595)：已启动验证的内核 Mach-O，16,644,224 字节，`LC_UUID=6E01E30C-5396-303F-B8FB-06927ECF9522`。
- [内核源码与改动说明](releases/stage595/README.md)：本次 RPMh MX/MMCX 电源轨保底修复和依赖源码。
- [Reno Ace 安装说明与限制](RENOACE_INSTALL.md)：设备范围、验证过的路径和跨设备要求。

SHA-256：

```text
874b9003139361136220de19d24cc6eed6ad0e97c90dcb009a95096bb0fb5661  releases/stage595/mach_kernel595
6cdebc6839a5132ac1d8c8ba8a13254e475845a67adaa80ae5334b731f90a5b2  releases/stage595/source/sweet_pmem595.c
3b0fa9d3d7c84e4e77d4d45e0e5acdcacd5ecb7dcca4adf88ebd6b56e1126713  releases/stage595/source/sweet_pmem_camera592.inc
72588183cb74c487e341c39b49befdbbdc53b4a0290f7a624947adce29550a56  releases/stage595/source/sweet_pmem_smmu570.h
```

## 完整安装镜像状态

当前公开的是核心内核和相关源码；**没有公开完整可刷写候选镜像**。本地 Stage 595 候选包保留了开发机的 `/chosen/unique-chip-id` 与 Wi‑Fi/蓝牙地址，并包含 Apple 设备树、系统启动缓存及 Qualcomm 无线固件等第三方组件。替换身份字段可以降低设备信息泄露风险，但不能解决这些组件的公开再分发授权问题。候选包还要求 Stage 573 基线及设备专用启动环境，不能安全地用于其他型号。完整镜像在完成逐项授权审查并按目标设备构建前，不放入公开 Releases。

## 验证状态

Stage 595 在开发用 PCLM10 上启动并通过显示回归检查：显示保持 90 Hz，前摄探针撤销临时电源票后 `MMCX`/`MX` 聚合档位仍不低于 3，桌面可正常解锁和刷新；该轮记录 `panics=0`、`serr=0`、`media_crash=0`。

这只证明上述单台 PCLM10 的特定安装环境。它不代表其他批次、其他 Reno Ace 型号或不同引导链已验证。不要将内核文件直接写入 `boot`、`recovery` 或 `dtbo` 分区。
