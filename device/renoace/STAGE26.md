# STAGE26 — A640 GPU 与无线接入

2026-11-13。承接 [STAGE25](STAGE25.md) 用户确认的 SpringBoard/UI 启动。
目标为真实 GPU 加速、Wi-Fi、蓝牙和接近原生的使用体验；本页不把代码编译或服务注册当成硬件成功。

## 已落地的 GPU 代码

`tools/prepare_renoace_gpu.py` 在社区固定的 ios-sweet 基线上复用
`NWylynko/ios-flame@745c4341af86089efb0df851fa8a27fb8face624`
的 A640 GMU/HFI、GPU SMMU、SQE/CP、PM4 提交与 Metal v2 用户客户端。
不移植 Pixel 的 USB、触控或引导链，继续使用当前 PCLM10 的 QCOM CDC、S3706 和 UEFI。

- 真机 DTB 的 `qcom,chipid` 为 `0x06040001`，与参考 A640 核心一致。
- ZAP 从 Pixel 的 `0x9a915000` 改到本机保留区 `0x99515000 + 0x2000`。
- framebuffer 从 `0x9c400000` 改到 `0x9d000000`；面板高度为 2400。
- Metal v2 外部内存池改为实测 DRAM bank 2 的 `0x180000000 + 0x20000000`。
  参考实现的 `0xc4000000..0x100000000` 与当前 XNU 内存重叠，不能照搬。
  启动时若内核已管理此池则拒绝 GPU bring-up，不继续分配。
- CPU 编译改为 `cortex-a55+crypto`，避免 Apple 默认 CPU 引入本机没有的 EOR3/SHA3 指令。
- 修复超过 4 GiB 物理页号移位的截断；`/dev/pmem` 默认关闭，需显式启动参数开启。
- GPU ready 之前要求 CP_MEM_WRITE 读回及 16×16 BGRA 二维拷贝逐像素比较成功。
  测试只用分配的 16 MiB GPU 核心池，不改面板或应用缓冲区。

`.github/workflows/renoace-ios16-gpu.yml` 固定社区、ios-sweet、flame 和构建器提交，
构建 XNU 8796。现阶段不启用 Metal 服务，直到对应用户态插件安装并验证。

社区启动打包器新增必填 `--identity-seed`，必须继续使用当前设备的相同私有种子，
避免改变已建立的 MobileGestalt 身份。可选 `--gpu-firmware` 指向本地四文件目录；
固件以原始二进制存入 ADT `/chosen/gpufw,<文件名>`，缺失、空文件或越界长度直接报错。
四项打包测试通过；实际 OP4A89 固件的 ADT 读回逐字节一致，两个 MAC 与可启动镜像一致。
外部 GPU 池已对照实测 DRAM bank、Android 保留区和当前 XNU 窗口完成不重叠检查。

## 固件与无线

本地 GPU 固件来自 OP4A89 专属 vendor 仓库
`ArrowOS-Devices/android_vendor_oppo_op4a89@6db9c79be8d27ab19b8a8f2fb3733402b22f564d`。
四个 GMU/SQE/ZAP 文件的长度和 Git blob ID 已逐个校验，SHA-256 记录在私有
`out/community-pclm10/gpu-firmware/source.json`。固件本体不加入公开仓库。
这不是本机分区转储，是否能通过本机 TrustZone 认证仍需实测。

已读取旧 live.dtb：ICNSS 位于 `0x18800000`，MSA 指向板级 WLAN 保留区；
蓝牙候选高速 GENI UART 为启用的 `0xc8c000`，不能使用禁用的 `0xa84000`。
live DT 的 `/vendor/bt_wcn3990` 明确声明 `qca,wcn3990`；UART 为 QUPv3 SE13，
active 引脚为 GPIO 43/46（CTS/RX）、44（RTS）、45（TX），复用功能 `qup13`。
BT 电源为 ldoa7 1800 mV、ldoc2 1304 mV、ldoc11 3312 mV；WLAN 共用这些电源。
WLAN DT 初始 ldoc11 为 3000 mV、允许上限 3312 mV；现有准备器与蓝牙后端暂统一请求
3312 mV，避免 WLAN 重启把蓝牙电压降回初始值，后续由统一资源所有者实现省电投票。
`bt_en_active` 的 GPIO172 也出现在 DT，
但未据此认定它就是实际 BT 使能控制链。
固件加载、GENI UART/HCI 传输、校准和 iOS 蓝牙协议栈接入尚待实现与验证。
flame 提供 Wi-Fi 的 wland/en0 参考，但其蓝牙未实现，不能当成已有可用蓝牙驱动。

`tools/prepare_renoace_wifi.py` 复用同一固定 flame 提交的用户态 wland，生成独立输出树：
MSA 改为本机 `0x9b000000`、大小仍按 live DT 的 1 MiB；modem 区限制为本机 160 MiB；
ldoc11 使用本机 DT 允许且满足 BT 的 3312 mV；仅引用 `bdwlan-pclm10.bin`，不回退 Pixel 板级数据。
WLFW 和 WMI 共用与 ADT 相同种子生成的 MAC。参考固定 DMA 池 `0xe0000000` 在本机属于
XNU，已删除；改为 `/dev/pmem` 分配并维护缓存。内核 PMEM 分配限定在 4 GiB 以下，
用户态再次检查 32 位上界。失败的 daemon 重启可能保留内存至重启，不能提前释放仍可能被 DMA 使用的池。

内核准备程序同时加入 `/dev/wlan`、station、en0/Apple80211 和 IOKit 网络桥源码；
`sweetwifid`、`sweetpmem` 均默认关闭，避免没有本机固件和校准时启动无线。
准备源码不等于无线已运行。本机 modem/WLAN 固件、BDF、PD 元数据与校准副本仍需就绪，
再编译、安装 wland，并显式启用接口；不会把其他设备校准写入本机校准分区。
无线源码生成/ADT 身份一致性测试通过；DMA 分配器使用现有离线 Linux 构建容器真实编译并运行，
验证零长度/溢出请求、池耗尽、超过 4 GiB 地址与分配失败路径。完整 wland 的 iOS SDK 编译
已在本地完成，229408 字节，使用本机私有身份；尚未安装或启动，不作为无线工作的证明。

尝试临时用备份 recovery 覆盖 boot 来读取本机固件时被自动审批拒绝，操作未执行；
改为从上述固定 vendor 来源获取输入，手机仍保留用户确认可启动的 iOS boot。

GitHub CI 发布也被自动审批拒绝，两次尝试均未执行 push。
只读核对确认当前登录用户拥有公开仓库 `cfy114514/renoace-ios26` 的 ADMIN 权限，
但审批仍要求用户明确同意将本次源码和内核构建产物公开至该目的地。
在获得该许可前，本地保存与测试继续，不能宣称新内核已完成云构建或刷入。

## 实测边界

### 本地 Linux 编译路线（2026-11-13）

公开 CI 上传受审批限制后，改为本地编译，不再尝试公开推送。
`device/renoace/kernel-builder/` 复用固定 UniXNU Linux 工具链；本地 Docker
镜像已完成带 XNU 类型内建函数的 LLVM 编译，日志为私有
`out/community-pclm10/linux-toolchain-build.log`。源码准备阶段已成功运行：
固定 macOS13.5 对应 Apple 开源依赖，补齐 libpthread/BearSSL，应用 Linux
awk、汇编语法、kextsymboltool 兼容修正；结果在 `kernel-linux-gpu/inputs.json`。
已补齐 Availability 公共声明，完成 libcc_kext，正在编译 XNU 主体；新 Clang 的
void 指针兼容修复保留原有类型签名校验，并通过实际定制编译器的正反用例。
这不代表完整内核已经编译。Windows 熄屏期间只运行后台 CLI，不使用桌面交互。

Wi-Fi 输入方面，已从本机旧 persist 备份只读提取 `bdwlan.bin` 与
`bdwlan_19081.bin`，均为 26328 字节，只差两个字节，两者的 16 位字异或校验均为
`0xffff`。原厂 `Art-Chen/android_device_oppo_OP4A89` 的
`rootdir/bin/init.oppo.wifi.sh`（Git blob
`4b3e46e5218a811202d3b47d36d9c30595c16982`）明确按项目 19081 选择
`bdwlan_19081.bin`，再复制到活动路径 `bdwlan.bin`。首次 bring-up 保留本机备份中
已有的活动文件，避免丢弃两字节差异；模板另存，不覆盖活动文件。
活动文件已暂存为私有 `radio-firmware-stage/var/local/fw/modem/bdwlan-pclm10.bin`，
长度、校验及逐字节读回通过。来源记录为
`out/community-pclm10/radio-persist/manifest.json`，未装入手机或验证无线加载。
modem 固件及 PD 元数据仍待补齐。备份及手机校准分区未修改。

蓝牙已新增 [UART/HCI 后端](bluetooth/README.md)，复用现有 PMEM，配置本机 GPIO43–46、
GCC S1 时钟、FIFO 收发和 WCN3990 上电脉冲，再查询真实 EDL 版本。
Linux 宿主编译与模拟 MMIO/响应测试通过；完整 iOS arm64 交叉编译也已完成，68256 字节。
它仍待安装和实机运行，
不是已验证的蓝牙控制器驱动或 iOS 协议栈接入。

已确认：用户可见 UI、XNU 八核、2816 MiB、HFS+ 根、USB 日志和认证重启控制。
待确认：新 GPU 内核编译/刷入、GPU 自检、面板 GPU present、Metal 应用渲染、
Wi-Fi 扫描/关联/DHCP/实际流量、蓝牙控制器通信/扫描/配对/实际传输与长期稳定性。
