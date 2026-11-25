# PCLM10 WLAN bring-up

当前优先处理 Wi-Fi；蓝牙任务保持关闭。沿用固定 ios-flame 的 WCN3990
`wland`，板级差异由 `tools/prepare_renoace_wifi.py` 准备，保留本机身份与固件。
仅安装程序或固件不算 WLAN 工作，需要实测扫描、关联、DHCP 和实际流量。

本机 MPSS 区为 `0x8dc00000 + 0x0a000000`，MSA 为
`0x9b000000 + 0x100000`。BDF、modem、CR 固件及 RMTFS 副本均来自此手机，
52 个安装文件已通过分批安装器提交。大 `modem.b24` 在读取时从三个固定分片
恢复；读取器检查长度、完整读取及内存上限。RMTFS 使用私有副本，不写校准分区。

系统 Wi-Fi 路径还需要 `sweetwifid=1` 和 `/arm-io/wlan` 节点；
`tools/prepare_renoace_bootfiles.py::enable_native_wifi` 补上与固定内核匹配的
`flame,wcn3990` 节点，保留其余节点和 MAC。`wland` 完成扫描后通过 `/dev/wlan`
发 HELLO，内核再建立 en0，由系统 wifid 和 configd 处理选择网络及 DHCP。
该路径的代码存在不代表本机已经完成上述阶段。

## DHCP 与启动会话

### 信号发布与 attempt42 的一格图标

`local-device/phone-ui-20261114T045614Z/phone-stride-decoded.png` 中底端小扇形为黑色、
上两层为灰色；仅凭这个图标不能判定没有互联网。对应
`local-device/ios16-firstboot-20261114T044622Z/xnu-usb-console.bin` 记录了：

- 27726 ms 自动关联选择的 AP 为 2457 MHz、RSSI −45 dBm。
- 28991 ms 发出 link-up，39808 ms 才首次向内核发布 BSS 扫描列表，相差 10817 ms。
- SystemConfiguration 的主接口是 en0，接口和服务 IPv4 地址一致，默认路由和 DNS
  已发布，原生 HTTPS 返回 HTTP 200 / 69 bytes；关联后 Apple80211 STATE 为 RUN。
- 日志只写 RSSI 查询 `answered`，没有其返回数值；不能由此确认状态栏实际收到 −45。

可复现的代码根因是自动关联的发布顺序：固定 flame 的 `fw_link` 只有 SSID/BSSID，
没有 RSSI/信道。内核 0123/0124 在 link-up 时从已发布 BSS 中按 BSSID 取样；没有样本
时将信号和频率留为 0，并立即发送 Apple80211 link 事件。原 `bridge_link` 未先发布
已有的扫描结果，首次事件因此可能缺失信号信息。0124 虽然在后续 BSS 到达时更新缓存，
但不补发同一个 link-up 事件。这个缺口与截图持续一格之间的完整因果关系仍待实机查询。

`prepare_renoace_wifi.py::prepare_link_state` 现在先复用已有 BSS 发布逻辑，再发
`FW_LINK`；不启动新扫描，不伪造 RSSI，也不提前发送 `FW_SCAN_DONE`。正常扫描完成
仍走原来的完成通知。断开连接不发布 BSS，缺少新鲜样本仍保持未知值。
原生测试实际执行固定内核的 BSS/link 接收分支与查询函数，覆盖同名不同 BSSID、
过期样本、重复 link-up、断开、扫描完成和无样本情形；移除修复后，首次 link 事件
的 −45 dBm 断言失败。

主代理集成后可在关联刚完成及一次正常扫描完成后各运行一次：

```sh
/var/local/bin/wland net-status
```

该命令在任何 PMEM 初始化前分流，10 秒限时，只读取 Apple80211 GET 13（STATE）、
16（52 字节 RSSI，含原始 unit/all/all_ext）、103（CURRENT_NETWORK 的前 24 字节，
仅数值信号和信道字段），以及 SystemConfiguration 的 IPv4/DNS/Link 状态。
不读取密钥、SSID/BSSID 或私有配置，不设时钟，不启动浏览器或无线硬件。
`nettest` 也输出同一组信号数值；退出码不能代替逐项状态与页面检查。

- 若首次 CURRENT_NETWORK 的信道/RSSI 为 0，而扫描后变成 10/约 −45，说明测量发布
  时序仍缺失；对比本修复的首个 link 事件。
- 若 CURRENT_NETWORK 与 RSSI 都已给出相同负值、STATE=4，但图标仍一格，继续检查
  wifid 对 RSSI `unit` 的解释和状态栏缓存/通知，不能靠修改 DHCP 或硬设满格修复。
- 若 RSSI 与 CURRENT_NETWORK 不一致，需由主代理检查内核站点快照与当前 BSSID
  对应关系；若二者都随实际位置变化而变弱，才有信号确实弱的依据。

2026-11-14 离线验证：`test_renoace_wifi_state`、`test_renoace_wifi` 和原有网络权限/
DHCP 子进程调度两项测试，共 10 项通过；新增原生 C 检查使用 ASan/UBSan。
完整 wland 使用固定 iPhoneOS16.5 SDK、arm64 iOS16 目标及 `-Werror` 编译链接通过，
并校验 Mach-O 目标、内嵌 ad-hoc 签名与 `pclm10_wifi_netstatus` 符号。
工作区和 SDK 均以只读方式挂载，编译与测试写入独立临时目录；没有替换活动 out 产物。
该构建使用测试身份，仅用于编译检查；主代理必须重新 prepare/build 后按正式流程集成。

本轮只完成离线修复和验证，未声称修复真机图标。没有修改网络权限、DHCP 配置、
蓝牙或 GPU 路径，HTTP 成功也不代表 Safari 复杂网页显示通过。

`network-config.c` 在 HELLO 建立 en0 后，使用固定 iOS16 SDK 中导出的
SystemConfiguration 接口检查该接口的服务，补上缺失的当前网络集合、服务和 IPv4
协议，并启用 DHCP。配置提交、应用和同步后必须读回 DHCP；失败保留无线进程，
间隔两秒重试，最多十次。私有 API 通过动态符号解析调用，wland 链接
CoreFoundation。配置读回成功仍不等于已经收到 DHCP 租约。

`network-privileges.c` 为当前进程添加两项精确的原生网络权限检查：socket
delegate 和 validated resolver。进程必须是 platform binary，且主程序已验证签名
中的对应 entitlement 必须为布尔真；其他权限继续拒绝。此策略在内核准备阶段
接入 AMFI，原生 ASan/UBSan 测试覆盖权限不匹配、非平台程序和非布尔值。

`nettest.m` 复用固定上游的 DNS、TCP、NSURLSession HTTPS 测试，并读取真实
SystemConfiguration 地址、路由与 DNS 状态。主进程看到有效 en0 IPv4 地址稳定
至少三秒后，通过 `posix_spawn` 启动一个独立 `wland nettest`；子进程先检查
时钟和网络，再打开浏览器。主进程非阻塞回收，诊断由 100 秒 alarm 限时，
不阻塞无线轮询。上游的 SIGCHLD=SIG_IGN 会自动回收子进程，因此调度器将
ECHILD 作为没有退出状态的完成事件；创建失败最多重试三次。
测试程序使用固定上游四项应用启动 entitlement，
完成 FrontBoard 激活后再通过 LaunchServices 投递 HTTPS URL。激活结果和网址
投递结果分别记录；只有手机页面截图才能证明 Safari 实际打开了网页。

2026-11-14 的 attempt 05 已在真机获得 DHCP 地址和默认路由，完成 DNS、
TCP 和 HTTPS HTTP 200 测试。Safari 当时停在旧网址编辑界面，Wi-Fi 图标仍灰，
因此该轮没有 Safari 网页显示成功的证明。当前测试与具体镜像以
[STAGE26](../STAGE26.md) 为准，不以子进程退出码替代逐项网络结果。

用户随后明确允许复用当前 Wi-Fi 凭据。匹配当前电脑网络与手机历史关联的 SSID 后，
私有 `wlan.conf` 通过固定路径安装器以 root/0600 保存，复用上游 `join_poll`，
不加入密码到源码或版本化记录。attempt 09 已在新启动中自动关联并通过 DHCP、
DNS、TCP 和 HTTPS。attempt 10 改用每次启动一次的 `wland up 0`，
同一镜像不刷写地再次启动后，也自动关联、取得 DHCP 并通过 HTTPS。
给 WebKit GPU 进程提供 Metal 后，Safari 的苹果测试页截图显示 Success；
Bing 复杂页面仍黑屏，灰色信号图标仍未修复。另一个临时 NSURLSession 已能取得
Bing HTML HTTP 200，但这不证明 Safari 的 DOM、脚本和子资源已完成。

自动弹出页面的诊断流程需要 launchd 环境变量 `PCLM10_NETTEST`：
`apple` 打开固定的苹果测试页，`bing` 打开固定的 Bing 首页，`baidu` 打开百度首页；
没有该变量时，
仍进行 DHCP 配置和无线轮询，但不启动浏览器测试。URL 不从环境中直接接受，
只在固定地址之间选择。`local` 使用 `127.0.0.1:47680` 上的本机测试页，
只在独立诊断子进程中监听，最多 40 秒、64 个请求。页面依次报告脚本开始、
Canvas2D 像素读回、WebGL 着色器绘制读回与 60 次动画回调耗时；回调耗时不等于
实际显示帧率。服务不读取文件或凭据，也不记录请求头，只接收固定阶段名和受限数字。
WebGL 上下文、错误与着色器信息通过限定长度的 URL 编码字段回传；
Canvas 同时显示 PNG 副本，以区分像素生成和图层上屏问题。
原生 ASan/UBSan 测试实际通过 loopback socket 验证页面、阶段白名单、错误协议与
数值边界。正常 Wi-Fi 启动不会运行这个服务。原生 C 测试覆盖默认不启动子进程、
原有自动回收/重试行为及 URL 选择。

`safari-preferences.m` 只由显式 `PCLM10_SAFARI_METAL=enable` 诊断启动调用，
也可执行 `wland safari-gpu restore` 恢复。独立子进程切换为 mobile 身份，
使用该系统 SafariCore 的 `safari_browserDefaults` 选择浏览器实际的配置容器，
只修改 `WebKitExperimentalWebGLUsingMetal` 和
`WebKitExperimentalUseGPUProcessForWebGLEnabled`。键名及 Safari 启动覆盖初值的
行为来自本次 iOS16 缓存的原生反汇编。原值（包括未设置）先保存为 mobile/0600
私有文件，提交后逐项读回；恢复移除原本不存在的值。此前 attempt 25 的两个
WebKitDebug 值会先根据独立的旧备份恢复。不能以偏好读回成功代替 WebGL 渲染成功。

显式 `PCLM10_ANGLE_PROBE=1` 在独立子进程中先选择浏览器设备策略，再加载本机
ANGLE 并指定 Metal 后端。attempt 29–31 的 EGL 1.5、着色器对象创建、清屏和绿色像素
读回通过；这个直接探针不执行 GLSL。Safari 的独立网页测试在 attempt 31 真实编译、
执行了 WebGL 顶点/片段着色器，三角形的绿色像素读回及 GL_NO_ERROR 均通过。
其前置修复为采样器 LOD 接口和配套前端/Rust 多重采样解析纹理绑定。300 秒内没有
日志记录的进程崩溃，手机截图也确认绿色 WebGL 画布上屏。原始 Canvas2D 图层仍为空白，
PNG 副本正常；复杂网站和稳定帧率仍待验收。

attempt 34 增加 `translateZ(0)` / `will-change` 的独立 Canvas2D 对照，其像素读回
同样正确，手机截图仍为空白。attempt 35 的显式 ANGLE 分支还运行独立 CoreGraphics
图像探针：240×80、pitch 960、81920 字节的 BGRA IOSurface，绘制红底和蓝色中央块，
分别检查原始像素、快照到 CPU bitmap、快照到同尺寸同格式 IOSurface，以及图像引用
到 bitmap。四项红色检查点均实机通过。这不覆盖缩放、宽色域或跨进程图像传递，
也不以像素正确性推定每个操作使用 GPU。正常无线启动不运行这些显式诊断。

attempt 36 用同一图形栈重测 Bing：独立 NSURLSession 返回 HTTP 200，
Safari 截图却仍是黑色内容区，不能把 HTML 获取成功当作网页显示成功。
attempt 37 把源像素轮询移到快照和转绘之后，四项像素仍正确；同时记录实际
Safari 画布的 IOSurface 修改标记，40 条有界采样均为 0，包含 GPU 已写入新颜色
之后的样本。这只是缓存失效方向的线索，尚未以此宣称根因或正式驱动修复。

RMTFS 的 `.buffer` 缓存改用 `kern.bootsessionuuid` 区分启动，不再依赖
`kern.boottime`。本机时钟重置时，旧开机时间会重复，导致把前一轮的物理地址误当成
当前已分配且完成 hyp_assign 的缓冲区。旧时间戳、其他启动的 UUID、未对齐或超出
32 位范围的地址均不复用；无法取得启动标识时拒绝缓存。原生 ASan/UBSan 测试
覆盖同一启动复用、跨启动重新分配及上述失败条件。

16 MiB 连续 DMA 池的首次申请有过暂时失败；分配器最多立即尝试三次，仍失败
则返回原来的错误，不在当前启动内重启 modem。原生分配测试覆盖首次失败后成功、
三次都失败、地址上界和池耗尽。attempt 05 已在相同大小和地址限制下完成初始化。

## 单次实机试跑

```sh
PCLM10_NETTEST=apple wland up-once wifi-20261114-01
```

`up-once` 在任何 PMEM/SMEM/MMIO 访问前，独占创建
`/var/local/wland.once.<attempt>` 并完成 fsync、close 和 sync，再提高自身内存限额，
执行完整 `up 0`。同一标记已存在时跳过硬件；标记提交失败时也停止。
这样硬件访问异常后再次开机不会自动重试同一个实验。标记由 root 持有，标识只允许
1–32 位小写字母、数字及连字符。新尝试使用新标识，必须从全新手机启动开始，
不能在同一手机启动内反复启动 modem。

原生 C ASan/UBSan 测试覆盖持久标记、重复调用、失败的 fsync、
无效标识和预先存在的符号链接；准备器测试确认标记检查先于 PMEM 初始化。
原有固件分片、PD 表序列化和 DMA 池测试也已通过。

首轮私有 `radio-userland-wifi-once-sealed/wland` 已交叉编译并检查 Mach-O 签名页：
234800 字节，SHA-256
`086891f60895ca201d88bc16c242544c01d48a9382c653705d574b75d79d8349`。
试跑镜像 `ios16-wifi-once-01-linux-20261114/boot-sweet.img`，SHA-256
`0b5f2876cde555ad9e7aa5418d079f63e5a784b48a300690461c59436cd2602e`；
对应的移除任务恢复镜像 `ios16-wifi-idle-01-linux-20261114/boot-sweet.img`，
SHA-256 `2bd09e0a907353cae130688bdd4108e34d357e2ca2927165a0517afe63b15ead`。
两者沿用已启动的固件安装内核、GPU 和内存设置，不重刷 root 或固件。
试跑暂复用安装器已有的固定 radio plist 路径，任务 Label 为
`org.renoace.wland`，实际执行 wland；没有蓝牙命令。

当前刷入状态和实际运行结果以 [STAGE26](../STAGE26.md) 与源锁中的当前镜像为准；
SSID 和密码只通过手机设置或私有本地配置输入，不写入版本库。
