# OPPO Reno Ace iOS 16.7 (`20H392`) 全栈适配 — Stage 505 实装快照与 T3 Code 交接档案

> **生成时间**：2026-11-24（Stage 505 实机闭环、Wave 2/3 全线离线过审收口后）
> **工作区根目录**：`C:\Users\123\Documents\ChatGPT\IOS ON RENO ACE`
> **档案定位**：供 T3 Code 新会话中的 Antigravity（Hypervisor / 监工总控）与多并发 `6.2sol routing group`（执行子代理集群）**零历史上下文直接接棒**的唯一交接入口。

---

## 1. 唯一真相源与当前在机状态（冻结红线：`<=505` 只读）

- **目标设备**：OPPO Reno Ace（`PCLM10` / `OP4A89` / `SM8150` / Fastboot 序列号 `5790640e` / XNU USB 控制串口 `COM9`），运行 iOS 16.7 (`20H392`)。
- **当前在机实装阶段**：**Stage 505 (`perf-90fps505`)**
  - 运行时台账：`device/renoace/runtime505-20261124.json`（`33,742 B`, `sha256=13cf2e98e663250a67ce41fadd426f932d822a4655220a03257304735500822e`，镜像 `out/community-pclm10/combined-native505/runtime505-20261124.json` 逐字节全等）。
  - 锁文件：`sources.lock.json`（`221,359 B`, `sha256=3589123b3b19f8f878be02216c77168af6bb6bacd9fe325c1d3c415f9d6225b8`）。
  - 在机内核：`out/community-pclm10/combined-kernel505/mach_kernel505`（`16,519,712 B`, `headroom=257,504 B`, `undefined=0`, `sha256=1ed8cff5ab5ec5e30ee80f1ec1f1441aa251d40da39b83defc1673528cc4205e`）。
  - 在机启动镜像：`out/community-pclm10/combined-native505/candidate-505-from-504/boot-sweet.img`（`80,257,024 B`, `sha256=0faeb70a6216cabe07f196d13b8afbfe26fd2cc9aa9cb002114acad429c9af00`）；配对回滚包 `out/community-pclm10/combined-native505/rollback-504-from-505/boot-sweet.img`（`115b0d04b6258515e768cf43b76e4aaf4436ad176ca5db7af01fc43b6debdab0`）。
  - **不可变约束**：`runtime501..505` 以及 `<=505` 所有历史阶段目录**一律冻结只读，严禁修改**。
- **最新实机健康快照（停刷原因）**：
  - 最近捕获 `local-device/ios16-firstboot-20261124T132702Z/xnu-usb-console.bin`（`860,374 B`, `sha256=0b8f9fde8cf17862d83ba79931a385ecc00cf32e0405289e800192f6e2d6af26`）：Stage 505 长期稳态运行（`flips=71990 retires=71990 resets=0`, `DVFS371 tr=14913/2570`, `0 panic / 0 hfi_no_ack / 0 DeviceLost`）。
  - 最新 `PCLM10 MP2650_346` 读数为 **`vbat=7450 mV`（前序采样 `7350 / 7375 mV`）、`soc=21%`、`temp_cc=3600`**。因 **`vbat < 7500 mV`** 触发硬件安全门禁，已暂停刷写 Stage 506，手机停泊在 Stage 505 充电中。

---

## 2. 近期已实机验证关单成果摘要 (`[已实机验证]`)

1. **Stage 504 (`touch-fast504`)** — `device/renoace/runtime504-20261124.json`（`28,886 B`, `a0886f4fc6e9aca3d40c9f53fb3010e3813cd74fdd01724b13e1cdae65d62c59`）：
   - S3706 触摸切换为 TLMM GPIO 55/56 缓存快 bitbang I2C + 3 次出错自动回退守卫 + AW8697 震动马达慢速守卫 + `180 Hz (5555 us)` 主动周期（对齐 90 Hz）。
   - 实机 S3706 `err=0`、`AW8697 id=0x97 glb=0->0`、`0 fallback`；`125310Z:L2209` 实测捕获 `SWEET TOUCH: S3706 cadence armed bus+report=4958 us period=5555 us fast=1 irq122_idle=0 irq122_act=1`。
2. **Stage 505 (`perf-90fps505`)** — `device/renoace/runtime505-20261124.json`：
   - 仅替换 `link-504.filelist` `L359` (`sweet_gpu505.o`) 与 `L366` (`sweet_cpufreq505.o`)；统一 `sweet_dvfs371.h`；`SWEET DVFS505:`（`sdp_tb=1` 扩至 `touch_boost || gpu_boost`，`prime_floor=1497`，直读真实 GPU `busy_pct` / `over_budget`，GPU `50 ms` DCVS，`>8.5 ms` 抢占升档至 `lvl 5/6`，拓宽 `lvl 2/3->4` 冷唤醒）。
   - 首启 `125537Z` 实测 `bst=2` 期间解锁至 **`perf=2419 / prime=2956 / gpu=675 MHz`**，`bst=0` 回落 **`1286 MHz`**。
   - Wi-Fi 65s `125727Z`：`Xiaomi_B4F4` DHCP `192.168.31.109`、`BT361 adv=187 err=0`，**`L426` 实测快速触控周期 `SWEET TOUCH: S3706 cadence armed bus+report=3608 us period=5555 us fast=1 irq122_idle=0 irq122_act=0`**。
   - 纯触控压测（`125924Z..130118Z`，`0` 截图）：Maps 启动由 Stage 504 `(45, 42)` 升至 **`swaps=66 / presents=52`**；Desktop 6 轮升至 **`swaps=66 / presents=55`**、`flips +1049 (2453->3502)`；同时实证此时 `clean_dcache64` + 2 槽 `dbuf502` `busy_drop +301 (765->1066)` 成为下一主要瓶颈。全程 `0 panic / 0 hfi_no_ack / 0 DeviceLost / 0 rpmh_poison / 0 fallback / 0 SWEET DVFS495`。

---

## 3. 已通过离线只读审计、待串行上机的 11 个模块总表 (`[已离线过审，待实机验证]`)

以下模块均已完成双编译器 Sanitizer（GCC ASan+UBSan+LSan & Clang-18 UBSan-trap `0` 告警）+ ARM64 编译/签名/干链接，且全部 `device_tested=false, flashed=false`、`pyc=0, pycache=0, png=0`：

| 类别 | 目录 (`out/community-pclm10/...`) | 核心交付物与实测 SHA-256 | 核心能力与说明 |
| :--- | :--- | :--- | :--- |
| **GNSS 整包 (随时首刷)** | `combined-native506/` | `candidate-506-from-505/boot-sweet.img` (`80,257,024 B`, `ac61a6ad941c5acc0ed8026f46e93d0683986d359eb5278756af033e05f60c2c`)<br>`rollback-505-from-506/boot-sweet.img` (`1fd7d3622c27f9ace2621a5dedf13b58ffb5859f67ac16e12cc73dfa5a40a484`) | 纯用户态更新（保持 Stage 505 内核），已注册 `flash-native188.py` (`native-506` / `rollback-505-from-506`) 且 `native-506 --validate-only` 输出 `NATIVE506_AND_MATCHED_RECOVERY_VALIDATED`。电量 `>=7500 mV` 后可直刷。 |
| **GNSS Mux** | `gnss-wland506/` | `wland` (`301,568 B`, `0881146d0737588f9aacf6e8b5068b9bc3d5b2c4f8e270fb924c0e6fdd5de894`) | 基于 `wifi-idle450/wland`，增 `/var/run/qrtr.sock` 非阻塞只读白名单多路复用，Wi-Fi 零干扰，断连自动补 `STOP_REQ (0x0023)`。 |
| **GNSS 触发** | `gnss-btctl506/` | `btctl` (`249,776 B`, `1eb3293f03e235bf257fdf7bf6b352accb8bbfd4cba2b78db668852d420934df`) | 基于在机 `music-paths485`（`243,152 B`）全功能无损保留，尾部增加 45s+15s `[GNSS506]` 探针及 `apps-gnss-probe506` 子命令。 |
| **GNSS 注入** | `gnss-locationd508/` | `gnss_locationd_bridge508` (`92,432 B`, `256bbc46b1bcd937a2eb574cac3e502c434a8f02a45e968bea821ee5b7046803`) | `dlopen` `CoreLocation` `CLSimulationManager` 推送真实卫星经纬度进 `locationd`，不改系统二进制、0 UUID 泄漏。 |
| **流畅度三期** | `perf-dcache507/` | `sweet_gpu507.o` (`271,672 B`, `b5f179edc6b933b3a137ac379c4cd7384a4b096696418f36be843c9d3ee5dac4`)<br>`SweetFramebuffer507.cpo` (`659,464 B`, `5239855ae9de9aed07eb47fb819e6e7eed4059a5b31005181d385300b4acfab7`) | 干链接 `mach_kernel507`（`16,537,144 B`, `3cd7d8f27a313798c5a0e026af91a8f237a221b964691810ffa23e025fb19e56`, `nm -u=0`）。实现 64B 矩形裁剪、`swap()` 异步预清、前置 `dbuf502` 闸门与 `flipTimerFired` 退避消除 `RETIRE_WAIT` 级联丢帧（`sweet_dcache_seed_skip=0` 默认关）。 |
| **蓝牙探针** | `bt-probe506/` | `bt_user_probe506` (`113,696 B`, `4bdfa482a1be8de7ec742c6755be3a7d679406092a4fdf0435d57b47c1459e5b`) | 纯用户态 `CBCentralManager` / `CBPeripheralManager` / `dlopen BluetoothManager` + 脱敏日志探针，0 新增 UUID。 |
| **蓝牙内核修复** | `bt-owner-kernel508/` | `reno_bt_owner508.o` (`63,592 B`, `dd5a2c2afd02445e879b243f8cf422d18d29b0f4e55c279b3e00fe7abab8fc6c`) | 方案 B：基于真机 `link-505.command.json` `L75` `bt-peer192/reno_bt_owner192.o`（`reno_bt_owner167.c`）保留 `132 callback-only`，移植 `HCI_Reset 0x0C03` OFF/ON 与 `epoch` 断连恢复；干链接 `mach_kernel508`（`16,519,760 B`, `33844097f529f06986dc90349f72b33a3748c5ad1ee9683aa865ad7f16bf3dc6`, `nm -u=0`）。 |
| **陀螺仪 / SLPI** | `slpi-imu506/` | `slpi_probe506` (`90,960 B`, `cf753d9fac69e03a426914bb50650bb34df8bb33ae7a4c87136d4a6cb8c37d06`) | 实证 `modem.img` `SLPI.MDT` + `B00..B20` 重定位 `0x97300000->0x98100000` 匹配 `live.dtb` `pil_slpi_region` (`20 MiB`)，含 QMI SEE `0x190` 原型。 |
| **SE4 共享 I2C** | `se4-i2c-probe506/` | `sweet_se4_probe506.o` (`77,160 B`, `65b7e8ef73874300ec32ef642cc9da1552bd792dadd70bf0251f4b78243cfb61`) | QUPv3 SE4 `0x00890000` 只读探测 `MAX98927L/R (0x39/0x3a)` 与 `PM8008 (0x08/0x04)`；硬门禁拦截充电芯片 `0x10/0x18/0x0c` 写 (`-EPERM`)。 |
| **音频 / ADSP** | `audio-adsp508/` | `adsp_probe508` (`71,968 B`, `b017aa22c6294d4eb20b733720a9f7be8819c1e86ffbe61e178c38db8003e5b4`) | 实证 `live.dtb` `qcom,lpass@17300000` (`pas-id=1`) 与 `ADSP.MDT` `0x8be00000->0x9b200000` (`30 MiB`) 重定位，对接在机 `audio-hal369` `/dev/renoace-audio` 契约。 |
| **相机 / CCI** | `camera-cci507/` | `sweet_cci_probe507.o` (`72,184 B`, `d31809679dc25817a6697434d02e18684229d6da4ed7a46f278f9a7d5ec486c0`) | 全仓 13.2 万文件扫描 `CAMERA_ICP.elf` 与 vendor 相机二进制均为 `0` 命中；完成只读 `cci0/cci1` Chip-ID 探测原型。 |

---

## 4. 核心踩坑事实与工程红线（必读，违者极易回归）

1. **两个极易认错的真机基线**：
   - **在机 `btctl`（`243,152 B`, `56af3a76...`）是 `out/community-pclm10/music-paths485/`**，不是 `apps-restore370`（后者才 `215,696 B`）。改用户态 `btctl` 必须以 `music-paths485` 为起点，否则会抹掉 Photos/Music 修复。
   - **在机 `reno_bt_owner` 位于 `out/community-pclm10/combined-kernel505/link-505.command.json` L75（`bt-peer192/reno_bt_owner192.o`）**，源码在 `bt-peer192/source/reno_bt_owner167.c`（包含 `132 callback-only`），不在 `link-505.filelist` 里。
   - **纯 bootfile 更新包的回滚差异**：如 Stage 506 同时更新 `bootfile,wland` 和 `bootfile,btctl`，其 `rollback-505-from-506` 内包含逆向 SHA envelope（`prior=new, desired=old`），因此校验用 `common.tree_with(scope, state, old[7]) == old[4]`，不能直接断言 `rollback_sha == source_sha`。
2. **真机与仓库硬性红线**：
   - **离线并发 / 真机单例独占**：允许多个 `6.2sol routing group` 子代理在**互不冲突的隔离目录**内并行研发、交叉编译与宿主 Sanitizer 单测（严禁两个代理并发修改同一目录、`flash-native188.py` 或 `sources.lock.json`）；**物理 USB / `COM9`、Fastboot 及真机刷写/实测同一时刻仅允许唯一执行代理单例串行独占**，每次真机上机严格单主题一次一个 Stage。
   - **刷前电量与温度门禁**：必须先只读观测确认 **`vbat >= 7500 mV && temp_cc < 4200`**，不达标严禁刷机。
   - **回滚校验禁区**：**严禁**对 `rollback-*` 模式执行 `flash-native188.py ... --validate-only`（其 `guard` 检查要求前向已写入）。
   - **严禁截屏与字节码**：`tools/renoace_phone_ui.py` **严禁**传 `--screenshot` 或 `snapshot`（保证 `png=0`）；Python 一律 `python -X utf8 -B` 且设 `PYTHONDONTWRITEBYTECODE=1`（保证 `pyc=0, __pycache__=0`）。
   - **换行符与镜像**：除 `bootargs.txt` 与 `preparation.json` 保持 CRLF 外，所有源码/脚本/文档/JSON **一律纯 LF**。
   - **禁用反汇编与禁止造假**：禁止对 iOS 系统框架做大规模 `llvm-objdump` 反汇编；所有测试结果与实机数据必须严格以工具实测输出为唯一依据，未在实机运行的只能标 `[已离线过审，待实机验证]`。

---

## 5. 标准操作命令与后续推荐上机顺序

### 常用实机命令速查（`PYTHONDONTWRITEBYTECODE=1`，工作目录项目根）
- **15s 电量温度预检（只读）**：
  `python -X utf8 -B out/community-pclm10/observe-wifi.py --observe-seconds 15`
- **打包校验（仅前向包）**：
  `python -X utf8 -B out/community-pclm10/flash-native188.py native-NNN --validate-only`
- **确认重启并核验 Fastboot**：
  `python -X utf8 -B out/community-pclm10/reboot-confirmed-console.py <preflight_xnu_usb_console_bin>` 然后 `fastboot devices`（核对 `5790640e fastboot`）
- **刷写与首启 20s 观测**：
  `python -X utf8 -B out/community-pclm10/flash-native188.py native-NNN`
- **异常回滚**：
  `python -X utf8 -B out/community-pclm10/reboot-confirmed-console.py <latest_console_bin>` 然后 `python -X utf8 -B out/community-pclm10/flash-native188.py rollback-MMM-from-NNN`
- **65s Wi-Fi/蓝牙/GNSS 稳态观察**：
  `python -X utf8 -B out/community-pclm10/observe-wifi.py --observe-seconds 65`
- **无截图 UI 触控压测**：
  `python -X utf8 -B tools/renoace_phone_ui.py home|tap|swipe|desktop`

### 推荐单主题串行上机顺序
1. **Stage 506**：直刷已过审 `combined-native506` -> 实测 Wi-Fi + `wland` `/var/run/qrtr.sock` + `btctl` `[GNSS506]` 真机 Modem `0:4c` GNSS 返回 -> 归档 `runtime506`。
2. **Stage 507**：合入已过审 `perf-dcache507`（仅替 `L359` `sweet_gpu507.o` 与 `L1063` `SweetFramebuffer507.cpo`）-> 打包审计 -> 同口径无截图 90 FPS 压测对比 `copy-avg` 与 `busy_drop`。
3. **Stage 508**：合入已过审 `bt-owner-kernel508`（仅替 `link-505/507.command.json` `L75`）+ 随用户态带入 `bt_user_probe506` -> 实测 BLE/Classic 扫描与蓝牙开关 OFF/ON 恢复。
4. **Stage 509+**：依次推进 `gnss-locationd508` -> `slpi-imu506`（陀螺仪/IMU PIL）-> `se4-i2c-probe506` + `audio-adsp508`（扬声器与 `/dev/renoace-audio`）-> `camera-cci507`（CCI 只读传感器探测与外部相机固件补齐评估）。
