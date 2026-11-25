# 本地 Linux 内核构建

2026-11-15：当前117沿用下述115内核，只安装selector116实际新编译的Metal库。
`out/community-pclm10/gpu-userland-selector116/`保留源码输入、release archive、
签名及ABI验证；只有参数化selector的51次必败搜索被跳过，没有缓存可变值。
15项提交、20.1秒启动观察及1318事件输入确认已通过，桌面截图正常。
没有合格显示窗口，不宣称FPS改善。回退必须用
`ios16-rollback-115-from-selector117-linux-20261115`配套包恢复根文件；
原115镜像单独刷回不足以撤销新库。随后未发送重启命令却捕获了新开机记录，
未捕获panic、原因未定；不能宣称长期稳定。用户随后报告电量耗尽。
实测见`device/renoace/runtime117-20261115.json`及`unexpected-boot117-20261115.json`。

2026-11-15：115在97的私有`renoace-wifi-native67-private`缓存上完成实际增量
编译/完整链接，只有`QcomXnuUsbDebug.c`的五行日志发送预留发生变化；该私有
缓存现为115，不能再原样重放97增量脚本。内核SHA256为
`4fc18f8cb2b0fa071ddeb0eda33cd6cfe466a06983fdb813e52d8914a6900393`。
`apply_usb_recovery`会依次应用错误恢复及`pclm10-usb-control-replies.patch`，
避免从全新源码准备时丢失回复预留。旧新真实控制代码的饱和发送队列复现通过，
Windows换行源码重放也匹配115输入；主机XNU工作树未被替换。
已刷入115，20.1秒启动检查通过，30秒负载中1310条输入含松手全部获得ACK，
前后拒绝均为0。该轮没有合格显示时间窗口，不作为GPU提速或面板FPS证据。
具体构建与实测见`out/community-pclm10/kernel-usb115/`及
`device/renoace/runtime115-20261115.json`。

目标是已经经过 `tools/prepare_renoace_gpu.py` 准备的 XNU 8796.141.3，
不是把手机切换到 UniXNU 的 iOS17/26 内核。源码和构建结果只留在本地。

工具链来自 `UniXNU/UniXNU@95ad78129203442c3c14c02336303adbddf8d0a3`
的 `scripts/linux/`。Docker 构建上下文只包含该目录、此处 Dockerfile 和
记录每个文件 SHA-256 的 `source-pin.json`，不要把整个工作区作为上下文。
现有上下文为私有 `out/community-pclm10/linux-builder-context/`。

```powershell
docker build --progress plain -t renoace-xnu-linux:95ad781 out/community-pclm10/linux-builder-context
docker run --rm --mount "type=bind,source=$PWD,target=/workspace" --mount "type=volume,source=renoace-ios165-sdk,target=/iossdk,readonly" --workdir /workspace --env GIT_CONFIG_COUNT=2 --env GIT_CONFIG_KEY_0=safe.directory --env GIT_CONFIG_VALUE_0=/workspace/references/UniXNU-community --env GIT_CONFIG_KEY_1=safe.directory --env GIT_CONFIG_VALUE_1=/workspace/out/community-pclm10/xnu-gpu renoace-xnu-linux:95ad781 python3 device/renoace/kernel-builder/build.py --xnu out/community-pclm10/xnu-gpu --out out/community-pclm10/kernel-linux-gpu --ios-sdk /iossdk/repo/iPhoneOS16.5.sdk
```

`--prepare-only` 只准备源码和头文件，不宣称内核已编译。它复用已固定的
libpthread、BearSSL 提供脚本及上游 Linux 兼容修改；Apple 开源依赖提交在
`build.py` 中固定。Windows CRLF 脚本经 Python 文本读取后交给 bash 执行。
`inputs.json` 记录依赖和关键驱动源码哈希，成功构建后才生成内核 `SHA256SUMS`。
第51版构建增加 `power` 分组，记录电池服务、GPIO/协议头文件和 SPMI 源码；`ui_control` 同时记录
DWC3 实现及头文件，便于绑定电量与 USB 修复的实际编译输入。
48/50 已有镜像及其清单保持原样；新增追踪字段不代表旧镜像已包含行为修复。

电源实现以 `device/renoace/battery/` 为准，由 `prepare_renoace_gpu.py:apply_battery`
复制到已准备的 XNU。第51版在50版缓存上仅替换三个电池文件，完整编译/链接已通过；
共享缓存现已推进到已刷入的writer54内核，历史增量脚本不能再直接重放；
主机的 `xnu-gpu` 源码仍为53，writer54的五个改动文件单独保存在
`out/community-pclm10/writer54-kernel/`。51/53只默认读取PM8150B状态，
没有 `sweetbattery=1`；GPIO采样、真实电量、充放电方向和关机仍需实机验证。
模拟回归覆盖GPIO13、协议59、实际poll15个场景；不能据此认定充电或电量已正常。

第53版通过 `prepare_renoace_gpu.py:apply_usb_recovery` 重放
`patches/pclm10-usb-error-recovery.patch`。它在错误恢复时先停止并确认halt，
持续ACK待处理事件，再执行CSFTRST重建资源；启动确认真实退出halt，
adapter保留回调错误直到完整恢复成功。不要在已有准备树上重跑完整GPU准备，
以免混入另一套writer-sync ABI候选；新准备树统一重放此补丁。
26个生产源码定向场景、独立复验及9个Clang边界探针通过，完整内核已链接；
通用模块检查仍被既有HID解析输出语义和缺少JSON编译记录阻断。
启动/停止等待上限10ms，既有PHY settle在恢复guard内增加51ms；
物理重新枚举、时序与中断延迟尚未验收，PHY冷启动也未实现。
包53只替换51的内核，ADT/参数/根文件保持相同；回退48的前驱哈希已核对兼容。
53已实际刷入并完成300秒启动观察、10文件安装、8CPU初始化、原生HTTPS及桌面截图；
USB控制会话可用，故障复位/实物重枚举仍未验收。桌面采样27.84次送屏调用/秒，
较48版32.32次未提速；不能将这些计数当作面板帧率或已完成GPU优化。
精确哈希、审查及失败检查见 [STAGE26](../STAGE26.md)。

writer54在53上只改五个GPU writer文件，实际完整编译/链接已通过，内核SHA256
为 `96fe5299f9b46b09e470a0dc681745d07caf64e61f1d5d9e44b6e606e29ce281`，
大小16,272,256字节。必须配套新的Turnip与原生前端，已配对刷入并通过300秒观察和首次Canvas读回，未证明提速；详见 `../runtime54-20261114.json`。
首次链接因误将PATH设为宿主测试路径而选中ELF linker；保留
`attempt54-kernel-build.log`，恢复镜像默认Darwin shim后从精确候选输入继续，
成功日志为 `attempt54-kernel-build-b.log`，没有绕过输入哈希检查。

2026-11-14：CPU E/P 候选复用固定上游 sheng 的 Edge 初始推荐逻辑，适配
XNU8796 的桶初始化和启动阶段 pset 发布顺序。`prepare_renoace_gpu.py` 重放
`patches/pclm10-edge-fallback.patch`；构建清单记录调度器、PerfControl 注册和
板级拓扑文件。前台、交互及默认桶在没有平台 provider 时优先 P，保留显式推荐、
绑定和后台桶语义。频率策略维持 attempt48。
必须同时更新实际 boot ADT：CPU0–3 为 E/cluster0，CPU4–7 为 P/cluster1。
`patches/pclm10-cpu-adt.patch` 对应 community 的新 ADT 生成器；继承旧 ADT
打包时也必须更新这八个节点，不能只改生成器或只刷新 ADT。
候选来源和实测边界见 [CPU policy](../cpu-policy-20261114.json)。

额外需要只读 SDK 卷：`theos/sdks@0222fd5413cf4b9af096f37b4621afa2688572f7`
的 `iPhoneOS16.5.sdk` 放在卷的 `/repo/` 下。内核只从它复制三个
Availability 公共声明头；ABI 头仍来自 XNU 的 `installhdrs`。SDK 和构建输出不进入 Git。
构建器处理 Windows 文本换行、重复安装软链接，以及 Clang 24 的 C++ void 指针类型提取；
仍使用真正的 `__builtin_xnu_types_compatible`，正反类型用例由定制 Clang 实际编译。
SWEET 的 MASTER 配置继承 MacOSX，内核保持 `MacOSX / arm64-apple-macos13.5`，
与已启动的 dxb 构建一致；不是按手机用户态版本选择 iPhoneOS 内核配置。
这同时保留非加密 HFS 和原有 VM/Jetsam 条件，不增加 AppleKeyStore 或交换内存桩。
对象、符号和 SDK 根分别使用 `obj-macos/`、`sym-macos/`、`fakeroot-macos/`，
避免混入先前错误 iPhoneOS 平台的对象。固定上游辅助脚本仅在输出目录生成副本，
将 compiler-rt 的 iOS17 目标改为同一个 macOS13.5 目标；上游检出文件不变。
最终内核路径为输出目录下 `fakeroot-macos/System/Library/Kernels/kernel.development.sweet`。
无线用户态程序仍以 iOS16 为目标。

2026-11-13：完整 LLVM 工具链和 XNU 已在本地构建。CPU 目标修复后的内核已实机完成
GMU、ZAP、命令写回及 256 像素 blit 自检。实际定制 Clang 构建测试和启动缓存测试通过。
构建器覆盖镜像的 `DARWIN_TRIPLE`，旧镜像也不能把主内核隐式编译为 iOS。
最新压缩安装内核为 `d4e5c696fa7c5e2dc9d4640a3b1595507901fd7051b258c0ce59ea22ddac768d`，
归档在私有 `kernel-linux-gpu-zalloc/`，日志为 `kernel-linux-gpu-zalloc.log`。
它修复了 XNU `NO_ZCFUNCS` 下缺少 zalloc/zfree 的崩溃，已实机提交九个安装文件，
并再次通过 GMU、ZAP、命令写回及 256 像素 blit。
旧的 `8b505d...` 压缩内核存在该缺陷，不应继续使用；
上述硬件自检仍不代表 Metal 应用渲染成功。

## 无线用户态程序

`Dockerfile.userland` 使用独立 Clang/LLD 18，避免等待内核工具链；LLD 能读取真实 SDK 的
`.tbd`，并嵌入 ad-hoc 签名。内核工具链的 `codesign` 是空操作，不能用于签署用户态程序。

```powershell
docker build -t renoace-ios16-userland:clang18 -f device/renoace/kernel-builder/Dockerfile.userland device/renoace/kernel-builder
docker run --rm --network none --mount "type=bind,source=$PWD,target=/workspace" --mount "type=volume,source=renoace-ios165-sdk,target=/iossdk,readonly" --workdir /workspace renoace-ios16-userland:clang18 python3 device/renoace/kernel-builder/build-userland.py --sdk /iossdk/repo/iPhoneOS16.5.sdk --wifi out/community-pclm10/wifi-pclm10-ownpd --bluetooth out/community-pclm10/qbt-pclm10-wcn3990 --out out/community-pclm10/radio-userland-ownpd
```

`--wifi` 必须来自本项目准备器，使用本机私有身份种子和共享 ldoc11 3312 mV 策略。
`--bluetooth` 为必填参数，必须来自 `tools/prepare_renoace_bluetooth.py` 的 WCN3990 输出；
构建器核对组件固定提交、适配层和 Linux 源码哈希。准备步骤见 [Bluetooth](../bluetooth/README.md)。
2026-11-13 实际交叉编译成功：wland 229408 字节、btctl 89616 字节；`build.json` 保存哈希。

2026-11-14：`prepare_renoace_wifi.py` 同时接入固定分段读取器。
本机 `modem.b24` 为 30810176 字节，压缩后仍超过 ADT 上限；它分成
`modem.b24.part0/1/2`，前两段各 12MiB。wland 在原文件缺失时才从这三个
固定路径读取，核对分段长度、完整读取及总量上限，再合并为完整固件。
读取缓冲区额外补三个零字节，满足 `pm_wr` 对奇数长度段的字读取要求。
其它固件继续使用原始路径。此读取逻辑执行原生 ASan/UBSan 测试，覆盖缺段、
短段、超长段、分配/读取/seek 失败及文件句柄清理。

私有固件打包器：

```powershell
python tools/prepare_renoace_firmware.py --source out/community-pclm10/radio-firmware-stage --out out/community-pclm10/radio-firmware-bootfiles-20261114
```

它逐项核对本机 `package-with-bt.json`，从内核 C 表读取固定目标白名单，
生成三个载荷批次和 52 个文件。单批编码数据最多 15MiB，展开最多 48MiB；
实际 ADT 仍须通过 `prepare_renoace_bootfiles.embed()` 的 16MiB 总量检查。
每个文件沿用独立 SHA、旧值校验、独占临时文件、fsync、读回和原子 rename。
RMTFS 使用私有目录下的 0600 校准副本，不指向校准分区。
原生测试覆盖无 GPU 文件时固件目录仍被创建、幂等提交、不安全目录拒绝及
launchd 缓存提交依赖。所有固件批次提交完成后才允许启用无线初始化任务；
固件安装完成不等于 Wi-Fi 或蓝牙功能验收。
检查覆盖 arm64 Mach-O、iOS 16 最低目标与嵌入签名结构，不是签名密码学验证或手机运行证明。
较早的 btctl/wland 已通过固定路径安装器装入手机，蓝牙 probe 的执行和 SE13 时钟日志
已观察到；尚无 HCI 版本响应。新版 btctl 已接通初始化协议与板级 UART 回调，支持
`probe|initialize`；它仍不是常驻 UART.SK 服务。新版 btctl 与 QMI 计数修复后的 wland
已由固定路径安装器装入手机。WLAN PD 表已与本机的六个固件条目对齐，
包括 `tms/pdr_enabled`；三项 WLAN 测试通过。本机 modem 固件与校准副本已打包，
仍待安装和实测；本机蓝牙分区已取得并匹配手机 SHA-256，CR 固件已提取，
控制器实际 ROM/板号尚未测出。为隔离 USB 重置，蓝牙自动 probe 已暂时移出缓存；
iOS 蓝牙协议栈接入仍未完成。

## GPU 用户态与启动安装

`Dockerfile.gpu-userland` 和 `build-gpu-userland.py` 构建固定提交的 Metal2vulkan、
Turnip、SweetMetal2.bundle 与 m2vtest。最终 strip 后再用固定 SHA-256 的 rcodesign0.29.0
离线 ad-hoc 签署；构建器核对实际代码页与 bundle 资源哈希。输出只保存在私有目录。
签名检查和编译成功不代表 iOS 已接受插件或完成渲染。

`prepare_bridge()` 生成配套 Rust 入口，`prepare_native_frontend()` 生成对应 C 头文件。
多重采样解析使用新的 `nmb_render_encoder_new_with_resolves`，保留旧入口和旧描述符 ABI。
更新这组绑定时必须同时重建 Rust archive 和前端，不能链接旧缓存 archive。
USB 重启的 queued 回复只表示请求已入队；私有重启助手现保持 CDC 打开到设备断开，
并确认精确目标 fastboot 出现后才允许下一步，避免关闭串口使重启代次校验失效。
构建清单记录生成的 Rust、头文件哈希与 `pclm10-resolve-v1`。attempt 31 的 Safari
着色器绘制、绿色像素读回及画布上屏已通过；原始 Canvas2D 图层仍待修复。

`tools/prepare_renoace_bootfiles.py` 分两次装入：先安装完整 bundle，再装入测试程序与一次性
launchd probe。DarwinBoot 的 ADT 读取上限为 16MiB，打包器现在直接检查最终序列化长度。
较大的 GPU 文件使用 `PCLMZ001` zlib 封装；内核先验证展开长度、48MiB 总预算及原文 SHA-256，
再沿用临时文件、fsync、读回、原子替换和最后提交 launchd 缓存的流程。
压缩 bundle 已实机提交。`embed()` 同时把继承的 xsmall vnode 默认上限提高到
16384，保留更高已有值；实机 vnode 耗尽报错消失。XNU iOS16 的 boot-args 字段只有
608 字节，`validate_bootargs()` 拒绝超过 607 字节或带 NUL 的参数。私有打包和刷入
流程均核对 FAT 中的实际参数，确保 PMEM 与安装开关未被截断。
当前镜像、恢复边界和实测证据以 [STAGE26](../STAGE26.md) 为准。

可选的 `bootfile,wlan-conf` 只写 `/private/var/local/wlan.conf`，由 root 持有，权限为
0600；凭据只进入私有输出。它在安装表中位于 launchd 缓存之前，保留原有组索引，
并排除在固件组判定之外。GPU 更新仍需携带完整的四项 bundle 文件。
原生 C 回归测试直接执行组检查，覆盖独立配置、radio、完整与缺失的 GPU 文件组，
以及 probe 的依赖；不能通过放宽组检查来绕过缺少的文件。

后续实机尝试已进入 XNU/HFS/USB，但在安装完成前回到 fastboot，随后恢复了用户确认可启动的 boot。
源码与实际 XNU zlib 回归测试发现：内核定义 `NO_ZCFUNCS`，不能调用使用默认分配器的 `uncompress()`。
安装器已改用显式 kalloc 回调和 inflate，并拒绝尾随、截断或长度不符的数据；
实际 XNU 解压器的 ASan/UBSan 测试通过，旧代码的空回调崩溃已复现。
修复已在手机安装阶段生效；原生探针 compute/render/import 数值读回通过。GPU 最终缩放上屏已观察到，完整桌面合成仍待验收。

使用 Docker volume 缓存时，必须同时同步 `build.py` 和同目录的
`pclm10_bootfiles.c`。一次扩容回归由旧的安装器来源重新覆盖准备好的 XNU
源码导致；整套对象重建也会带入该旧来源。构建器现在在暂存前拒绝缺少自定义
zalloc/zfree 和完整输入检查的版本，`inputs.json` 的 driver 哈希须与工作区安装器
一致。回归测试覆盖旧来源被拒绝且不写入目标，以及正确来源可重复暂存。

Metal 前端准备器把缓存改到当前用户的缓存目录（0700），修复已观察到的
backboardd PermissionDenied。探针准备器把 stdout/stderr 接回 `/dev/null` 并取消
stdout 缓冲；启动参数 `sweetnull` 显式包含 `m2vtest,btctl,wland`，复用内核已有的
控制台转发。首次直接重定向 `/dev/console` 未产生可见探针结果，不能当作日志验证成功。
这些准备只写构建输出，固定参考源保持原样；缓存修复版前端已交叉编译、签署，
当前安装与渲染状态以 STAGE26 的具体阶段为准。

前端同时记录实际 `supportsExtendedXR10Formats` 方法返回值；没有该方法时记录
`-1`。移除强制 YES 与框架不再使用 XR 格式是两回事，须结合真机 pipeline
格式与页面像素判断，不能仅凭准备器分支或 GPU 命令完成认定渲染正确。

2026-11-14：同一个前端准备器补齐 `sharedMemorySize` / `dedicatedMemorySize`，
分别报告系统物理 RAM 和零独立显存；实机读回 6859784192 / 0 字节。
粗体触发的另一条路径落入苹果原生库拼接器，要求 `NBFunction.libraryData`
返回带 C++ 虚表的私有对象。当前桥接层在函数拼接的同步、异步及 archive 入口
直接返回 `MTLLibraryErrorUnsupported`，不提供假的库数据。此修复已交叉编译、
签署并安装，六项相关测试通过；CoreImage 动态库与滤镜仍未完整接通。

内存扩容由 `prepare_renoace_gpu.py` 的 `apply_memory()` 统一准备：内核根据实机连续
RAM 窗口扩展到 GPU 专用区之前，并核对 ADT 的 `/pram/reg` 已移动到
`<0xb7e00000 0x100000>`，才允许越过旧 panic 区。当前物理起点对应 6584MiB
系统窗口、512MiB 外部 GPU 池；1MiB 日志使用自身预留的 4MiB ramoops；不能把完整 8GiB 当成分配器空闲页。
GPU 启动池/页表和 WLAN DMA 保持在 4GiB 以下。进程正数限额在任务 ledger 与
memorystatus 两条路径统一提高至至少 2048MiB；ADT 保留默认不限额（0），probe job 为 2048MiB。
探针通过 sysctl 和 memorystatus 控制接口读取实际数值。早期 panic 会先经现有
非阻塞 USB backlog 和有界 drain 输出，再沿用已有重启处理；无需截图。
当前稳定性和实机结果见 STAGE26，内核可分配到新增页不代表用户态已稳定。


实机 FDT 的 header reserve map 也属于保留范围，不能只读取 `/reserved-memory`。
`derive_renoace_profile.py` 已将这类条目加入相同的 reservations 清单。当前保留
`0x180000000..0x190004000` 的 ABL 启动分配区。ARM64 的页号从 vm_page 数组索引
推导，不能直接让 pmap_next_page 跳过空洞；初始化器保留相应描述符并标为不可分配，
释放入口和初始化填充均避开这些页。范围及索引/队列行为已通过实际 C 代码的
ASan/UBSan 测试，实机页计数亦准确少 16385 页。稳定用户态仍需单独验收。

`apply_display()` 将固定上游的 GPU presenter 接入现有板级 framebuffer，保留背光及 CPU fallback；同时修正 GPU fit 下的触控归一化。每次启动最多固定八个、每个不超过 16MiB 的完整 BGRA swap surface，页对齐、范围、prepare/map 失败清理均执行实际 C++ sanitizer 测试。提高此上限前需实现 fence 回收；60Hz 参数仅为上限，不能据此宣称稳定 60 帧。
