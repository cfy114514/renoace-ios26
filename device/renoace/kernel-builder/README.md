# 本地 Linux 内核构建

目标是已经经过 `tools/prepare_renoace_gpu.py` 准备的 XNU 8796.141.3，
不是把手机切换到 UniXNU 的 iOS17/26 内核。源码和构建结果只留在本地。

工具链来自 `UniXNU/UniXNU@95ad78129203442c3c14c02336303adbddf8d0a3`
的 `scripts/linux/`。Docker 构建上下文只包含该目录、此处 Dockerfile 和
记录每个文件 SHA-256 的 `source-pin.json`，不要把整个工作区作为上下文。
现有上下文为私有 `out/community-pclm10/linux-builder-context/`。

```powershell
docker build --progress plain -t renoace-xnu-linux:95ad781 out/community-pclm10/linux-builder-context
docker run --rm --mount "type=bind,source=$PWD,target=/workspace" --workdir /workspace --env GIT_CONFIG_COUNT=2 --env GIT_CONFIG_KEY_0=safe.directory --env GIT_CONFIG_VALUE_0=/workspace/references/UniXNU-community --env GIT_CONFIG_KEY_1=safe.directory --env GIT_CONFIG_VALUE_1=/workspace/out/community-pclm10/xnu-gpu renoace-xnu-linux:95ad781 python3 device/renoace/kernel-builder/build.py --xnu out/community-pclm10/xnu-gpu --out out/community-pclm10/kernel-linux-gpu
```

`--prepare-only` 只准备源码和头文件，不宣称内核已编译。它复用已固定的
libpthread、BearSSL 提供脚本及上游 Linux 兼容修改；Apple 开源依赖提交在
`build.py` 中固定。Windows CRLF 脚本经 Python 文本读取后交给 bash 执行。
`inputs.json` 记录依赖和关键驱动源码哈希，成功构建后才生成内核 `SHA256SUMS`。

2026-11-13：源码准备已在本地容器完成。完整工具链仍在编译；
完整 XNU、GPU 硬件自检、Wi-Fi/蓝牙操作尚未验证。不要据此替换已知可启动镜像。
