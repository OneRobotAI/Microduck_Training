#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
export PATH="$HOME/.local/bin:/usr/lib/wsl/lib:$PATH"
if [ -n "${WSL_DISTRO_NAME:-}" ] && ! grep -qi 'microsoft-standard\|wsl2' /proc/sys/kernel/osrelease; then
    echo '请在 Windows 运行 wsl -l -v，确认默认发行版使用 WSL2。' >&2
    exit 1
fi
engine=${TRAINING_ROOT:-"$HOME/microduck-replica/software/training"}
if [ -z "${TRAINING_ROOT:-}" ] && [ ! -f "$engine/uv.lock" ]; then
    engine="$PWD/../training"
fi
if [ ! -f "$engine/uv.lock" ] || [ ! -f "$engine/src/mjlab_microduck/studio_train.py" ]; then
    echo "缺少训练引擎。请准备 $HOME/microduck-replica/software/training 或指定 TRAINING_ROOT。详见 docs/local-smoke.md。" >&2
    exit 1
fi
if ! nvidia-smi -L | grep -q GPU; then
    echo '未检测到 NVIDIA GPU，请检查驱动和 WSL2 的 GPU 支持。' >&2
    exit 1
fi
if ! command -v uv >/dev/null; then
    echo '请在 Linux 或 WSL2 内安装 uv 并将其加入 PATH。' >&2
    exit 1
fi
python="$engine/.venv/bin/python"
if [ ! -x "$python" ]; then
    if [ -e "$engine/.venv" ]; then
        echo '已有 .venv 缺少 Linux Python，请检查引擎目录，原环境已保留。' >&2
        exit 1
    fi
    echo '首次启动，正在安装 Python 3.12 和训练依赖，请保持网络连接。'
    (cd "$engine" && unset UV_PROJECT_ENVIRONMENT VIRTUAL_ENV && uv sync --frozen --python 3.12)
fi
echo "GPU 训练记录目录 $PWD/.real-state"
exec "$python" run.py --training-root "$engine" --state-dir "$PWD/.real-state" --port 8094 --open
