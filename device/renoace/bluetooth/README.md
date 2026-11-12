# PCLM10 蓝牙 UART bring-up

`btctl probe` 通过已有 `/dev/pmem` 访问本机 QUPv3 SE13，配置 UART FIFO，
投票本机三路电源，发送 WCN3990 的 2400 baud `c0` 关电脉冲与
115200 baud `fc` 上电脉冲，然后发送 HCI EDL 版本查询 `01 00 fc 01 19`。
只有收到格式正确的 WCN3990 vendor 版本事件才返回成功；没有硬件响应时失败。
这不是 iOS 蓝牙服务，不能据此宣称扫描、配对、音频或 BLE 可用。

```sh
sh device/renoace/bluetooth/build.sh PREPARED_PCLM10_WIFI_DIR OUTPUT_DIR
# 安装后在手机以 root 运行；内核必须显式启用 sweetpmem=1。
OUTPUT_DIR/btctl probe
```

完整 iOS arm64 交叉编译已通过，产物为私有 `radio-userland/btctl`（68256 字节）；
本地构建见 [kernel-builder](../kernel-builder/README.md)。安装与实机运行尚未完成。
Linux 宿主 C 编译和
模拟 MMIO 测试覆盖 FIFO 非整字边界、发送、超时、错误停机、忙端口拒绝、
两档脉冲波特率、共享电源及 EDL 响应解析。测试输出的版本字节是 fixture。

## 硬件边界

- 只操作 `0x00c8c000` 的 SE13、对应 GCC S1 时钟与 GPIO43–46。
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
