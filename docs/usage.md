# MicroDuck 训练平台使用说明

本文面向本机 Linux + NVIDIA GPU 的日常使用。更细的界面验收、Windows/WSL 和 SSH 训练见仓库内已有文档：

- 仓库入口：[README.md](../README.md)
- 训练台说明：[software/training-studio/README.md](../software/training-studio/README.md)
- 本机短试跑：[software/training-studio/docs/local-smoke.md](../software/training-studio/docs/local-smoke.md)
- 教鸭子新动作：[software/training-studio/web/custom-actions.md](../software/training-studio/web/custom-actions.md)
- 完全新的动作如何训练：[new-skill-training.md](new-skill-training.md)

## 1. 这套仓库做什么

仓库里主要有三部分：

| 目录 | 作用 |
|---|---|
| `software/training-studio` | 可视化训练台，浏览器操作训练、评估、导出 |
| `software/training` | HD1910 仿真训练引擎，真正跑 PPO / MuJoCo |
| `software/studio` | 训练台网页用到的三维模型和前端库 |

日常训练从训练台开始即可。训练引擎的原始日志、检查点和 TensorBoard 文件也写在 `software/training` 下。

## 2. 环境要求

真实 GPU 训练需要：

- Linux，或 Windows 上的 WSL2
- NVIDIA 驱动可用，`nvidia-smi` 能看到 GPU
- EGL 图形库，例如 Ubuntu 上的 `libEGL.so.1`
- 已安装 `uv`；没有时启动脚本会尝试安装
- 首次启动需要联网，建议预留至少 15 GB 空间

训练台固定使用引擎自己的锁定环境：`Python 3.12`、`torch==2.9.1`、`mjlab==1.3.0`。系统里或 conda 里已有的其他 torch 版本不会被直接拿来跑训练。如果本机 uv 缓存里已经有这些包，首次 `uv sync` 通常会复用缓存，不必重新下载。

没有 GPU 时，可以用演示模式熟悉页面。演示模式只生成合成曲线和示意回放，不会真正训练策略。

## 3. 启动训练台

在仓库根目录执行：

```bash
bash software/training-studio/start-gpu.sh
```

启动成功后打开：

- 训练台：<http://127.0.0.1:8094>
- 训练记录：<http://127.0.0.1:8094/#/experiments>
- 运行环境：<http://127.0.0.1:8094/#/environment>

请保留启动终端。关闭网页不会停止训练；关闭训练台服务会停止它拥有的训练进程。

其他启动方式：

```bash
# 无 GPU 演示，地址 http://127.0.0.1:8093
sh software/training-studio/start-demo.sh

# 使用原来的外置训练引擎
TRAINING_ROOT="$HOME/microduck-replica/software/training" \
  bash software/training-studio/start-gpu.sh
```

Windows 可双击 `software/training-studio/start-gpu.cmd`、`start-cloud.cmd` 或 `start-demo.cmd`。

## 4. 初步使用流程

第一次建议按这个顺序做。

### 4.1 检查运行环境

打开「运行环境」，确认真实模式、CUDA、图形后端和任务检查通过。缺依赖时先让启动脚本完成安装，再点「重新检测」。

### 4.2 先做短试跑

1. 打开「探索动作」或首页「新建训练」。
2. 选择 **HD1910 平地行走**。
3. 选择 **环境短试跑**。这一步固定为 64 个环境、5 轮，不能改成正式训练规模。
4. 等待状态变为完成。

短试跑只检查加载、仿真步进、优化器更新和检查点保存。5 轮通常还学不会走路；奖励为负、鸭子跌倒，都不能单独判定试跑失败。重点看是否无报错退出、指标有限、检查点能加载。

修改学习率、随机种子、动作目标或进阶参数后，需要用相同设置重新短试跑，才能开始正式训练。

### 4.3 正式训练

短试跑通过后，用同一配方开始正式训练。可按需要调整并行环境数、训练轮数和保存间隔。页面上的轮数进度表示计算完成了多少，不表示动作已经学会。

训练过程中可以暂停、继续或停止：

- **暂停**：保留进程和显存，恢复时从原进程继续
- **停止**：结束当前任务，已写入的检查点会保留
- **关闭浏览器**：训练继续
- **关闭训练台服务**：训练停止

同一服务一次只执行一个训练、评估或导出操作。

### 4.4 评估和导出

训练停止或完成后：

1. 在实验详情里选择一个检查点，例如 `model_4.pt`。
2. 点「评估」，查看策略回放。三维 CAD 外观和演示动作不能用来判断策略好坏。
3. 需要保存结果时再导出模型包。

行走任务的评估回放大约 250 步。短试跑导出只能证明流程可用，不能证明已经适合真机部署。

## 5. 日志和结果在哪里

真实 GPU 模式会同时写两处记录。备份或迁移时两处都要保留。

### 5.1 训练台记录

`start-gpu.sh` 把界面记录写在：

```text
software/training-studio/.real-state/runs/<实验ID>/run.json
```

例如：

```text
software/training-studio/.real-state/runs/14fe7680d5f4/run.json
```

这里保存实验名称、状态、参数、进度、最近指标，以及最多约 400 行控制台输出。页面上的奖励、回合长度、吞吐量来自这里。它不是完整的损失原文件。

演示模式默认写在 `software/training-studio/state/`，不要和真实训练记录混用。

### 5.2 引擎原始日志和检查点

真正的训练日志、TensorBoard 事件和 PT 检查点在：

```text
software/training/logs/rsl_rl/<实验目录名>/<时间>_studio_<实验ID>/
```

平地行走对应：

```text
software/training/logs/rsl_rl/microduck_hd1910_velocity/
```

一次运行目录里通常有：

| 文件 | 内容 |
|---|---|
| `events.out.tfevents.*` | 损失、奖励、学习率等原始曲线 |
| `model_*.pt` | 训练检查点 |
| `params/agent.yaml` | 当次 PPO / 网络配置 |
| `params/env.yaml` | 当次环境配置 |
| `*.onnx` | 评估或导出时生成的推理模型 |
| `git/` | 当次代码状态记录 |

实验详情或 `run.json` 里的 `engine_log_dir` 会给出这一次运行的绝对路径。

常见实验目录名：

| 配方 | 日志目录 |
|---|---|
| HD1910 平地行走、起伏地形 | `microduck_hd1910_velocity` |
| HD1910 单脚平衡 | `microduck_hd1910_balance` |
| HD1910 行走与倒地恢复 | `microduck_hd1910_velstand` |
| HD1910 独立起立 | `microduck_hd1910_standup` |
| 其他 HD1910 专项动作 | `microduck_hd1910_<动作名>`，例如坐下与站起为 `microduck_hd1910_sitstand` |

### 5.3 在页面上看日志

1. 打开「训练记录」，进入对应实验。
2. 查看进度、奖励曲线和控制台输出。
3. 打开「运行环境」可看当前 GPU、CPU、内存占用。这些是整机当前读数，不是某次实验的历史占用。

页面摘要便于盯训练是否还在跑。要看完整损失曲线，请用下面的原始文件。

### 5.4 用 TensorBoard 看损失原文件

损失原文件是各次运行目录里的 `events.out.tfevents.*`。常用字段包括：

- `Loss/value`
- `Loss/surrogate`
- `Loss/entropy`
- `Loss/learning_rate`
- `Train/mean_reward`
- `Episode_Reward/...`

在仓库根目录启动 TensorBoard：

```bash
software/training/.venv/bin/tensorboard \
  --logdir software/training/logs/rsl_rl/microduck_hd1910_velocity \
  --bind_all=false \
  --port 6006
```

然后打开 <http://127.0.0.1:6006>。如果要同时看多个任务，可以把 `--logdir` 改成 `software/training/logs/rsl_rl`。

只查看某一次实验时，把该次运行目录直接作为 `--logdir`：

```bash
software/training/.venv/bin/tensorboard \
  --logdir software/training/logs/rsl_rl/microduck_hd1910_velocity/2026-12-31_18-57-20_studio_14fe7680d5f4
```

训练还在进行时，TensorBoard 可以持续刷新。事件文件会随训练增长。

### 5.5 用命令行快速定位

列出当前真实训练记录：

```bash
ls software/training-studio/.real-state/runs
```

查看某次实验对应的引擎日志目录：

```bash
python3 - <<'PY'
import json
from pathlib import Path
rid = "14fe7680d5f4"  # 换成实际实验 ID
run = json.loads(Path(f"software/training-studio/.real-state/runs/{rid}/run.json").read_text())
print(run["status"], run["progress"])
print(run.get("engine_log_dir"))
PY
```

列出某次运行的原始文件：

```bash
ls -lh software/training/logs/rsl_rl/microduck_hd1910_velocity/<时间>_studio_<实验ID>
```

### 5.6 如何阅读这些结果

- 控制台和页面里的 `Mean reward` 是回合平均奖励，不是 PPO 损失本身。
- `Loss/value`、`Loss/surrogate`、`Loss/entropy` 才是优化器损失。
- 每个奖励项 `Episode_Reward/<名称>` 是加权后的值。惩罚项正常应小于等于 0。
- 短试跑和正式训练初期，鸭子跌倒或奖励偏低都常见。最终仍要看检查点评估回放。
- 检查点和 TensorBoard 文件留在引擎目录；训练台记录只保存引用。删掉引擎日志后，页面上的续训和部分产物会失效。

## 6. 完全新的动作

训练台只能启动已经登记的配方。要训练一个尚未接入的新动作，先把目标写成可验收规则，再做成 HD1910 训练任务，按短试跑、正式训练和回放验收来练。完整步骤见 [完全新的动作如何训练](new-skill-training.md)，训练台阅读页见 [教鸭子新动作](../software/training-studio/web/custom-actions.md) 第 6 节。

新任务保持 HD1910 的 61 维观测、14 维动作和 50 Hz，使用独立任务编号和实验目录。先在 `software/training/` 注册任务并完成 64 环境、5 轮短试跑；需要在训练台点选时，再把配方、评估名单和测试补进训练台白名单。只增加网页卡片不会形成可训练动作。

## 7. 命令行短训练

如果不通过训练台，也可以直接跑引擎。先安装锁定依赖：

```bash
cd software/training
uv sync --frozen --python 3.12
uv run --frozen train Mjlab-Velocity-Flat-MicroDuck-HD1910 \
  --env.scene.num-envs 64 \
  --agent.max-iterations 5 \
  --agent.logger tensorboard
```

这种方式的日志仍写在 `software/training/logs/rsl_rl/`，但目录名通常不含 `_studio_<实验ID>`，训练台也不会自动把它收进 `.real-state`。

## 8. 常见注意点

- 首次注册全部任务可能需要几十秒，环境预检最多等待约 60 秒。
- Ubuntu 若缺少 `libEGL.so.1`，安装 `libegl1` 后重新检测。
- 训练台真实模式只认 `software/training/.venv`，不会使用当前 conda 环境里的 torch。
- 5 轮短试跑和短时间正式训练都不能证明动作已经成熟，更不能直接上真机。
- 关闭服务前先确认没有仍需保留的训练任务。
