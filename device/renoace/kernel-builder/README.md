# 本地 Linux 内核构建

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

额外需要只读 SDK 卷：`theos/sdks@0222fd5413cf4b9af096f37b4621afa2688572f7`
的 `iPhoneOS16.5.sdk` 放在卷的 `/repo/` 下。内核只从它复制三个
Availability 公共声明头；ABI 头仍来自 XNU 的 `installhdrs`。SDK 和构建输出不进入 Git。
构建器处理 Windows 文本换行、重复安装软链接，以及 Clang 24 的 C++ void 指针类型提取；
仍使用真正的 `__builtin_xnu_types_compatible`，正反类型用例由定制 Clang 实际编译。

2026-11-13：完整 LLVM 工具链和 libcc_kext 已在本地构建，XNU 主体正在编译；
完整内核、GPU 硬件自检、Wi-Fi/蓝牙操作尚未验证。不要据此替换已知可启动镜像。

## 无线用户态程序

`Dockerfile.userland` 使用独立 Clang/LLD 18，避免等待内核工具链；LLD 能读取真实 SDK 的
`.tbd`，并嵌入 ad-hoc 签名。内核工具链的 `codesign` 是空操作，不能用于签署用户态程序。

```powershell
docker build -t renoace-ios16-userland:clang18 -f device/renoace/kernel-builder/Dockerfile.userland device/renoace/kernel-builder
docker run --rm --network none --mount "type=bind,source=$PWD,target=/workspace" --mount "type=volume,source=renoace-ios165-sdk,target=/iossdk,readonly" --workdir /workspace renoace-ios16-userland:clang18 python3 device/renoace/kernel-builder/build-userland.py --sdk /iossdk/repo/iPhoneOS16.5.sdk --wifi out/community-pclm10/wifi-pclm10-coex2 --out out/community-pclm10/radio-userland
```

`--wifi` 必须来自本项目准备器，使用本机私有身份种子和共享 ldoc11 3312 mV 策略。
2026-11-13 实际交叉编译成功：wland 229408 字节、btctl 68256 字节；`build.json` 保存哈希。
检查覆盖 arm64 Mach-O、iOS 16 最低目标与嵌入签名结构，不是签名密码学验证或手机运行证明。
两者尚未安装；modem 固件、启动安装与 iOS 蓝牙协议栈接入仍待完成。
