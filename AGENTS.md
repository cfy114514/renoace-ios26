# Reno Ace 工作区指令

- 本工作区的任务范围包括 GPU 驱动、CPU 调度、电池状态、Wi-Fi、蓝牙，以及 iOS 内置系统 App 功能恢复（Settings、Safari、Photos、Notes、Clock、Calculator、Calendar、Files、Messages、Phone、App Store、音频/媒体及可用传感器/外设等，遵循硬件安全与不可变性红线）。
- 沿用已有测试和实机记录。只验证本轮新改动和仍未确认的故障。刷写前核对目标设备与回退镜像，重启前先告知用户，启动后只做本轮所需的短观察。
- 新子代理显式指定 GPT-6.2-Sol（`gpt-6.2-sol`），推理强度为 `low`，同样遵守上述范围。
