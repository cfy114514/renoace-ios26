# Reno Ace Stage 516 交接

## 驻机状态

本轮宿主未枚举到 COM9、ADB 或 Fastboot，未能发起串口重启或重新采集 TWRP 电源与 boot。未执行刷写。

最近一次已记录的 TWRP 停泊为 2026-11-24 23:45:46 UTC。电量 88%，Charging，电压 4.203 V，温度 27.5 °C，`current_now=-91`（节点原值），USB 输入电流字段为空。该次从 `/dev/block/sde11` 回读前 80,257,024 B，SHA-256 为 `6869176fb4ab4c9ed66e3de82dd5a7ccd8f41a5183070f21847e1b0950b94203`，匹配 Stage 516 正向镜像。证据位于 `local-device/ios16-confirmed-recovery-20261124T234546Z/`。若手机确认处于 TWRP 且仍保留此镜像，可点 Reboot → System 进入此前实机验证的 iOS 16.7。

宿主 TCP 18512 无监听。`device/renoace/runtime516-20261125.json` 与 `out/community-pclm10/combined-native516/runtime516-20261125.json` 逐字节相等，均为 9,628 B，SHA-256 为 `ad8689f9a4ad7e33c61ed0be23e8c6897178194d8f6bec7c0a79a699878ffd0c`。两份台账解析后均与 `sources.lock.json` 的 `community_ios16_gpu.current_boot_image` 相等。

## Stage 509 → 516 实机推进

依据 `device/renoace/runtime509-20261125.json` 至 `runtime516-20261125.json` 的相应实机记录。

| Stage | 结果 |
| --- | --- |
| 509 | [已实机验证] `bt_user_probe506` 看到 CoreBluetooth PoweredOn，Classic Inquiry 发现 2 台设备。 |
| 510 | [已实机验证] `gnss_locationd_bridge508`、CoreLocation `CLSimulationManager` 的 7 个 selectors、QMI_LOC 室内过滤及干净停止。 |
| 511 / 513 | [已实机验证] Stage 513 的 `mach_kernel513_se4_audio` 启动回放读出 `PM8008#2@0x04` REVID `00000001512c`，确认 MAX98927L/R 的复位脚 GPIO 148、37 均为 0，`/dev/pmem` 与 `/dev/renoace-audio` 内核接口就绪。 |
| 512 / 514 | [已实机验证] LAN HTTP 固件完整持久化，SLPI 24 个文件（6.20 MB）与 ADSP 17 个文件（12.42 MB）跨重启命中 `cached=1`。SMEM TOC 自条目兼容修复通过。 |
| 515 | [已实机验证] SLPI PIL 写入按 4 字节对齐，ADSP 启动时 `cx.lvl >= 385`，同一阶段将 SLPI（PAS 12）与 ADSP（PAS 1）拉起并打通 SMP2P 与 GLINK。 |
| 516 | [已实机验证] ADSP 完成 SMP2P、GLINK `apr_audio_svc`、APR AVCS 与 AFE Quat TDM RX `0x9030` 静音握手，记录 `cleanup=0`。`btctl` 的 22 秒子进程期限在 `observe` 触发 SIGTERM。SLPI 完成 QRTR HELLO，动态发现 18 项服务，含 QMI SEE `0x190@9:12`，收到 2 个 QMI 响应、0 条 indication。台账记录核心基线全部通过、0 panic、0 原始设备标识泄露。 |
| 516 | [待后续实机验证] ADSP 完整观察周期及退出，SLPI IMU 订阅、采样和停止确认。Stage 516 台账保留 `trial_passed=false`。 |

## Stage 517 离线就绪

[待后续实机验证] `device_tested=false`，`flashed=false`。

- `fw-runner517/btctl`（267,824 B，`7aac8bf9…a781`）将 DSP 探针子进程期限从 22 秒延长至 45 秒，用于验证 ADSP 观察阶段超时修复。
- `slpi-imu517/slpi_probe509`（124,736 B，`1b735d09…02ac`）自适应 `fixed32` / `varint` 的 `msg_id`，解析 TLV `0x10/0x11`，启用 `register_updates=true` 并兼容 `0x0021` / `0x0022`。
- `combined-native517` 正向 `160986c9…ed63a`、回退 `ada2c069…cb36` 已注册并通过离线校验 `NATIVE517_AND_MATCHED_RECOVERY_VALIDATED`。后续实机验证入口为 `python out/community-pclm10/flash-native188.py native-517`。
