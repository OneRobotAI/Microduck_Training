# MicroDuck 训练平台

Windows 用户进入 [训练台目录](software/training-studio/README.md)，双击 `start-gpu.cmd` 使用 WSL2 本地 GPU，双击 `start-cloud.cmd` 连接 SSH 服务器，或双击 `start-demo.cmd` 体验演示。首次使用请看 [Windows 准备步骤](software/training-studio/docs/local-smoke.md)。

下载整个仓库并解压即可获得 Studio、[HD1910 训练引擎](software/training)、机器人模型和锁定依赖清单。Linux 用户在仓库根目录运行 `bash software/training-studio/start-gpu.sh`。启动后访问 http://127.0.0.1:8094 。

本机训练需要 Linux 或 WSL2、可用的 NVIDIA 驱动和 EGL。首次启动需要联网，缺少 uv 时启动器用 curl 下载并执行 Astral 官方安装脚本，然后安装 Python 3.12 和训练依赖。建议预留至少 15 GB 空间。已有 uv 时直接使用。演示模式无需 GPU。

保留原实验的用户可用 `TRAINING_ROOT="$HOME/microduck-replica/software/training" bash software/training-studio/start-gpu.sh` 使用原引擎与检查点。实验目录和权重需要单独备份。

许可见 [NOTICE](NOTICE.md)。GitHub 图标来自 [Primer Octicons](https://github.com/primer/octicons)，见 [MIT 许可](OCTICONS-LICENSE)。
