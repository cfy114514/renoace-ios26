# Reno Ace iOS 16 Settings：补充覆盖与粗体核对

核对日期：2026-11-14。此文件记录离线资源/镜像证据及主代理提供的观察；不写入主计划的实测 runs。本任务没有操作手机、USB、fastboot、PC 界面或发起重启，没有修改镜像、身份属性、共享缓存，没有 commit/push。

## 先交接：粗体仍是导航后状态丢失

主代理报告的顺序：

| 时刻 | 操作与现象 |
| --- | --- |
| 045614Z | 打开粗体，开关绿色且字重变粗 |
| 050100Z | 仅导航返回设置根页，字体恢复常规 |
| 050227Z | 仅导航重进显示与亮度，开关自行关闭 |

中间只有两次导航 tap，没有重启、没有 toggle-off；console 未识别崩溃。不能将此项记为 pass，也不能据此说“冻结已修复”。新用例 `additional.display.bold-navigation-persistence` 保留 `not-run`，执行归主代理。

扫描 `out/community-pclm10/settings-ios16-inventory/iOSRoot` 内 1042 份 plist/strings，关键词包含 `bold.?text`、独立 `bold`、`enhancelegibility`、`legibilityweight`。唯一粗体定义是：

```text
System/Library/NanoPreferenceBundles/General/AccessibilitySettings.bundle/AccessibilitySettings.plist
items[9]
id:    BoldTextEnabled
get:   boldTextEnabled:
set:   setBoldTextEnabled:specifier:
label: BOLD_TEXT_TITLE
```

这是 Watch 配套设置。**iPhone 的粗体 specifier、getter、setter、defaults 域、键、持久化文件路径均未找到。** 提取目录不包含可变的 mobile Preferences 数据；不能使用 Watch getter/setter 推断 iPhone 实现，也不能凭名称猜写 `com.apple.Accessibility` 下的键。

未找到静态定义不是“功能不存在”。iPhone 根设置、显示和辅助功能页面包含动态控制器生成的项目，需要定位本版本实际控制器及调用路径后才能确定固定 key。

## 42 镜像：两项 ADT 属性存在，外部 resolver 未启用

只读检查对象为 `out/community-pclm10/ios16-wifi-auto-42-linux-20261114/`。boot 哈希与 42 preparation 及已有安装记录对应；这是离线镜像关联证据，不是本任务从设备读回的镜像。`preparation.json` 自身的 `flashed=false`、`hardware_verified=false` 也不能单独证明安装。

| 对象 | SHA-256 |
| --- | --- |
| `boot-sweet.img` | `5726bddbcbd199eee053bb2c64e4d437f10b1ecb5e0125b87763b69f497446aa` |
| `pclm10-sweet.adt` | `b56da8ba571736a09633b5232dc409aa91cf24f4749616e7165ae15692d9ab96` |
| `kernel.development.sweet` | `a9717478c14078b4e5f2f813aaf3a3721596741c01bd1d86199558b20216ab1c` |

ADT 用 `references/ios-sweet/tools/adt.py::parse` 完整解析，消耗字节数等于文件长度。`/chosen/unique-chip-id` 存在且长 8 字节，`/chosen/chip-id` 存在且长 4 字节；没有输出其身份值。完整 ADT 和完整 kernel 各自仅在 FAT32 payload 中出现一次；完整 payload 仅在对应 boot 中出现一次。未使用上游 synthetic ID 覆盖本机身份。

内核文件：
`out/community-pclm10/kernel-linux-ui-control/fakeroot-macos/System/Library/Kernels/kernel.development.sweet`

交叉证据：

- `out/community-pclm10/xnu-gpu/config/MASTER.arm64.SWEET:34` 的 `FILESYS_BASE` 不含 `config_ext_resolver`；其它平台的配置不能代替 SWEET。
- 精确匹配哈希的内核没有 `_identitysvc`、`_kauth_identity_resolve` 符号。
- `_kauth_cred_guid2uid`、`_kauth_cred_guid2gid` 各 80 字节：比较 12 字节兼容前缀、取 GUID 尾部 UID/GID 并转换字节序，不匹配返回 ENOENT；两处前缀与源码完全相同，唯一调用目标已确认是 `_memcmp`。
- 对应源码是 `out/community-pclm10/xnu-gpu/bsd/kern/kern_credential.c:2038` 的 `#if CONFIG_EXT_RESOLVER == 0` 分支。

REA Ghidra 未配置且 Windows provider 不支持此 ARM64 Mach-O；上述二进制证据通过已有 Python capstone 和只读 Mach-O 符号/段解析取得，不冒充 REA Evidence。

因此，42 不吻合上游“ADT 缺这两项”或“编译启用了外部 resolver”的前提。仍未证明运行时发布了正确 IOPlatformUUID、CurrentHost 写入成功或具体容器 ACL 可访问。此核对不能外推为 43 镜像检查。

上游 `references/ios-flame/docs/ios-sweet/NOTES.md:75-77` 对 CurrentHost 路径也有先后记录：早期写 ByHost，后续观察写普通 plist。不要将 CurrentHost 直接等同于必须存在某个 ByHost 文件；应确认本版 API、用户、host、容器和实际文件路径。

## 43 的最新观察与下一次固定诊断

用户报告 43 启动已观察到 exec `cfprefsd`、`AccessibilityUIServer`、`com.apple.accessibility.mediaacc`，无已识别 crash。相关进程 exec 不等于偏好写入/刷新成功，也不能排除未识别的错误。深色模式已开启用于主代理的跨重启对照；本任务没有其重启后结果。

下一次 wland 可先接入以下有界只读诊断；本次没有实现或运行探针：

1. 记录构建、采样阶段、PID、euid/egid；明确 wland 是否以 root 运行。root 下的 CurrentUser 读取不代表 mobile 用户偏好。
2. `gethostuuid`：输出返回码、仅失败时的 errno、UUID 是否非零、同次运行内重复调用是否相同。IORegistry 仅查询 `IOPlatformUUID` 属性是否存在、类型/长度是否合法，以及与 API 结果是否一致。禁止输出身份值或枚举整个注册表。
3. 粗体的域和 key 尚未确认，必须先从本版本动态控制器/调用路径获得；Watch 的 key 不进入 allowlist。深色对照也只使用已确认的域和 key。
4. 对 allowlist 中每个固定 key，限定用户、host、容器组合，输出“缺失/存在、类型、允许的布尔或枚举值”。只读 API 不应顺带调用 SetValue、Synchronize、kill cfprefsd 或修改文件时间。
5. 在“切换前→切换后→返回根页后→重进后”采样，并与同阶段截图对应。文件位置确认后才检查该固定文件的 stat/读取结果；不扫描整个 Preferences，不输出包含 UUID 的 ByHost 文件名。
6. 若可读回，比较控制器使用的 getter 和持久层：切换后从未保存指向写入/命名空间问题；切换后保存但导航后改变指向覆盖/重建；保存值持续正确而 UI 回退指向读取/应用路径。它们都是待证实的分支，不能仅由进程启动日志定因。

## 补充覆盖和发现格式

`settings-additional-cases.json` 有 30 个页面目标、51 条带前置条件、步骤、效果断言和恢复条件的监督执行用例，全部 `not-run`。它不是自动点击脚本。

- 根页：飞行模式真实链路、通知投递/预览/展示、声音按键/键盘反馈、专注允许名单/定时、屏幕使用时间活动/限额/停用时间、键盘输入/文本替换/日期/后台任务、控制中心应用内访问/顺序、显示粗体/定时外观、主屏幕标记/搜索/新 App 位置。
- 辅助功能：显示标签/白点/亮度、动态视频、缩放焦点、旁白语音、朗读高亮/速率、键入反馈、辅助触控透明度、触控时长/重复/触感、便捷访问/背面、软件/实体键盘、单声道/平衡、外设、字幕、声音识别、语音控制、切换控制、引导式访问发现、快捷键、App 专属设置、按钮速度、Siri 输入发现。
- 13 条 driver、4 条 external-device 用例单列依赖；未知驱动能力不写成已确认缺失。账户/支付/紧急/抹除/密码不作为自动导航测试。

静态结果仍为 102 份来源中的 663 个候选行，稳定 ID 与旧产物逐项一致。32 个候选关联具体用例；其余 631 个保留 `needs_case_design`，不能声称全部已覆盖。328 个控制器/搜索引用只是发现线索。restricted、conditional 等分组可以重叠，不应相加当总数。

分类修正包括：真正链接与多选/单选列表分开，`PSListItemCell` 是选择项，`cellClass` 可提供控件类型，搜索索引和动态 bundle 引用不是屏幕行；保留 getter/setter/defaults、滑杆范围和原始页/组/行条件。未绑定候选 `tests=[]`，不再套通用模板。

`--observations` 导入主代理另存的离线观察。例如：

```json
{
  "schema_version": 1,
  "pages": [{
    "id": "notifications.app.fixture",
    "path": ["设置", "通知", "本地测试App"],
    "state": "notifications-enabled",
    "complete": true,
    "evidence": [{"path": "本地实际截图路径", "sha256": "替换为实际64位十六进制SHA256"}],
    "rows": [{"label": "允许通知", "control": "toggle", "enabled": true}]
  }]
}
```

示例证据占位符需替换后才能导入。新动态子页必须有完整 path；重复标签按页/状态/序号保留。行可关联本页 `case_ids` 或已有 `candidate_id`；新行标记需设计用例。仅完整遍历后明确列出的 `absent_case_ids` 才记状态相关 `not-visible`，未出现于导入文件不等于不可见。

导入只校验引用形状，不验证截图文件内容、哈希真实性或物理效果；可见行仍是 `not-run`，没有自动生成 pass。

验证命令为 `python -B -m unittest tools.tests.test_renoace_settings -v`。测试使用独立临时目录，真实资源集只读检查候选 ID、选择器和动态页面资源；CLI 测试同时确认错误输入不会覆盖已有临时结果。不覆盖既有 `out` 产物。未执行设备用例、跨重启持久性、驱动/外设效果或固定 key 探针。
