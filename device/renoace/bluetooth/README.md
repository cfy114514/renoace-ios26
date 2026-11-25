# PCLM10 蓝牙 UART bring-up

2026-11-15 当前实机为83，手机测试授权已恢复；开机蓝牙仍只回放旧journal，
没有重试初始化硬件。92已在91策略上实现独占FIFO UART的生产接口，完成宿主
MMIO故障检查和kernel67实际目标编译/严格链接。92尚未安装，持久worker、
固件/HCI及原生蓝牙服务接入仍未完成；quiesce不等于RFCLK2/全部电源已关。
详见 `out/community-pclm10/bt-uart92/HANDOFF.md`。以下为历史离线记录。

2026-11-15 离线进度：91 的共享电源、PMEM 独占和触摸/蓝牙共享时钟策略已完成
生产代码宿主测试及三份完整源码的实际内核目标编译/链接；尚未实现持久 UART owner，
也未制作或刷入新镜像。BT 独占 RFCLK2 的释放合同仍缺证据，相关 put 在任何关电前
返回 ENOTSUP 并保留状态，不能把它标成完整关机支持。
90 的 BlueTool bootstrap 已严格链接、验证实际 iOS16 导入和 ad-hoc 签名，
但未连接 kernel owner、未安装。配置 manufacturer=29 和 deepsleep 回复不构成本机
身份或初始化成功证明。详见[离线91记录](../bluetooth-offline91-20261115.json)。
当时用户要求“手机上先不动”，记录保持74；该限制之后已撤回，83已刷入。

以下为较早阶段的构建与诊断记录。

2026-11-14：`btctl initialize` 实机运行到 `initializing FIFO registers` 后，
USB 断开并重新启动；两次启动重复到同一位置，尚未捕获 panic 或具体失败寄存器。
恢复包已移除启动缓存中的蓝牙任务，并将独立 plist 设为
`Disabled=True, RunAtLoad=False`。准备器也默认生成禁用任务，防止以后重建时重新引入
启动循环。`LaunchOnlyOnce` 只限制一次启动内的执行，不能阻止每次重启后再次运行。
当前恢复镜像和观察记录见 [STAGE26](../STAGE26.md)；UART 故障解决前保持自启动关闭。

`btctl probe` 通过已有 `/dev/pmem` 访问本机 QUPv3 SE13，配置 UART FIFO，
投票本机三路电源，发送 WCN3990 的 2400 baud `c0` 关电脉冲与
115200 baud `fc` 上电脉冲，然后发送 HCI EDL 版本查询 `01 00 fc 01 19`。
只有收到格式正确的 WCN3990 vendor 版本事件才返回成功；没有硬件响应时失败。
这不是 iOS 蓝牙服务，不能据此宣称扫描、配对、音频或 BLE 可用。

```sh
sh device/renoace/bluetooth/build.sh PREPARED_PCLM10_WIFI_DIR PREPARED_WCN3990_DIR OUTPUT_DIR
# 安装后在手机以 root 运行；内核必须显式启用 sweetpmem=1。
OUTPUT_DIR/btctl probe
```

完整 iOS arm64 交叉编译已通过，当前安装产物为私有
`radio-userland-firmwareparts-sealed/btctl`（94928 字节），SHA-256 为
`6a04d1ea0f49eb3108e8e112255504c6c844698b11392af1f6ffb9a236f6f809`；
本地构建见 [kernel-builder](../kernel-builder/README.md)。当前日志已到达
SE13 时钟、GENI 固件、FIFO 配置读取及 GPIO43–46 配置；没有出现 RX 启动、
控制器上电或 HCI 版本应答，不能把已安装程序当作蓝牙工作证明。
Linux 宿主 C 编译和
模拟 MMIO 测试覆盖 FIFO 非整字边界、发送、超时、错误停机、忙端口拒绝、
两档脉冲波特率、共享电源及 EDL 响应解析。测试输出的版本字节是 fixture。

## WCN3990 协议核心

`tools/prepare_renoace_bluetooth.py` 复用
`UniXNU/QcaBluetooth@22ff97f93416452335bb61badb14c762da653487` 的 H4/IBS 和 Linux 初始化，
将两处控制器选择改为本机 DT 声明的 `QCA_WCN3990`。它按锁文件核对 Linux 源码哈希，
原样保存 Linux 文件和许可证；只修改项目生成目录中的兼容边界。
WCN3990 使用 vendor 事件而非 WCN7850 的 Command Complete 版本响应，
固件按真实 ROM 选择 `qca/crbtfwXX.tlv` 和 `qca/crnvXX.bin`。
兼容边界会把非零 TLV 下载状态返回为错误，避免原 Linux 路径只打印失败却继续初始化。
关闭流程不发送新型号的 pre-shutdown 命令，板级仍须实现实际关电脉冲。

```powershell
python references/QcaBluetooth/tools/prepare-linux.py
python tools/prepare_renoace_bluetooth.py --source references/QcaBluetooth --out out/community-pclm10/qbt-pclm10-wcn3990
```

原始 Linux 初始化已在本地 GCC + ASan/UBSan 下运行过模拟 WCN3990 控制器测试，
覆盖两种下载模式、NVM/地址、响应超时、固件缺失、HCI_RESET 与下载状态失败。
测试中的 ROM 2.1 和地址只是 fixture，不能用来选择本机固件。
三个协议源也已实际编译为 `arm64-apple-ios16.0` / `cortex-a55+crypto` 对象并形成静态库，
清单位于私有 `bt-protocol-ios16/build.json`。协议核心现已接入 `btctl initialize` 的
UART 回调；持续运行的 UART worker 与原生协议栈仍未接通。

## 固件初始化命令

`btctl initialize` 沿用同一 SE13 FIFO 后端和上电脉冲，再执行真实 WCN3990 初始化协议。
它从 `IODeviceTree:/chosen` 读取现有六字节蓝牙地址，拒绝缺失、全零和组播地址；
不生成新地址。只读取真实 ROM 选择的 `/var/local/fw/qca/crbtfwXX.tlv`、
`crnvXX.bin`，检查文件名、完整读取和 2 MiB 单文件上限。NVM 修改保留在内存副本中。
本机 CR 固件已与 WLAN 固件分批安装，完整文件集及分段读回有安装器 SHA 记录；
实际 ROM、板号及对应固件选择仍未测得。启动缓存不运行 `probe` 或 `initialize`。

```sh
# UART 故障隔离后，在有恢复通道的受控实测中以 root 手动运行。
OUTPUT_DIR/btctl initialize
```

初始化使用已有的 115200 baud，不启用未经实测的高速时钟；在没有 RX 唤醒中断前拒绝关闭时钟。
UART、协议接收或固件错误均返回失败并释放初始化对象。成功日志明确注明原生传输尚未连接；
命令随后关闭 FIFO，不是常驻蓝牙服务。实际生产回调已通过 GCC + ASan/UBSan 测试，
覆盖 DT 地址、固件输入边界、UART/协议错误和清理；这些测试不证明实机固件下载成功。
本机独立的 1 MiB `bluetooth` 分区已完成只读获取，CR 固件来源记录保存在
私有 `radio-own-bluetooth-20261113T112828Z/manifest.json`。本次恢复不重写已安装固件，
不修改该分区、persist、校准或 GPT。

对构建根中的 iOS16.7.16 / 20H392 `bluetoothd` 做了只读静态检查，
原始 SHA-256、UUID、UART.SK 字符串及候选函数引用记录在 [ios16-native.json](ios16-native.json)。
它包含 `com.apple.uart.sk.bluetooth`、`transport-speed` 与 `transport-encoding`；
因此 UART.SK 是可继续核对的接入点，尚未证明 ABI 或原生栈可用。
上游 iPadOS27 补丁有另一组二进制哈希和地址，不能直接套用；本机 daemon 未修改。
REA 的 Windows Ghidra 既未配置，也不支持该 Mach-O 路线；本次使用现有静态检查脚本，
没有取得 REA 反编译或运行证据。

## 硬件边界

- 只操作 `0x00c8c000` 的 SE13、对应 GCC wrapper2 S3 时钟与 GPIO43–46。
  不复位共享 QUP wrapper，不修改触控 SE0 的 RCG 或移除其时钟投票。
- 先拒绝已有活动命令；UART 固件协议必须为 2，FIFO 必须为 32 位且深度有效。
  未加载正确 GENI 固件则停止，不把任意固件当 UART 使用。
- 时钟使用原厂表中的 7.3728 MHz。DFS 开启时只接受能核对 M/N 的 level 0；
  不重写 ABL 的 DFS 表。其他配置必须先通过真实日志扩展适配。
- 引脚按 live DT 的 active 配置：qup13、2 mA；CTS/RX 无偏置，RTS 下拉、TX 上拉。
  不猜测 GPIO172 的使能用途，不改校准、NVM 或工厂地址。
- WLAN 与 BT 共用 ldoc11。两者暂统一请求 DT 允许的 3312 mV，退出或失败时不关闭
  共享电源。shortcut: 共享电源保留至重启，接入统一资源所有者后再实现省电投票。
- shortcut: FIFO 轮询仅用于控制器 bring-up，传输与延迟实测后再接中断/DMA。
  超时或寄存器访问失败后停止提交；需要重新启动手机才能可靠重试失败实例。

依据为固定 OPPO 内核 `289d6118ef783a281a8ecf0378e3c560ff6976c4` 的
`msm-4.14/drivers/tty/serial/msm_geni_serial.c`、
`drivers/platform/msm/qcom-geni-se.c`、`drivers/clk/qcom/gcc-sm8150.c`、
`drivers/clk/qcom/clk-rcg2.c` 及本机备份 live.dtb；上电脉冲与版本命令依据
Linux v6.12 `drivers/bluetooth/hci_qca.c`、`btqca.h`、`btqca.c`。
私有下载文件与 Git blob 来源记录存放于 `out/community-pclm10/bluetooth-source/`。
