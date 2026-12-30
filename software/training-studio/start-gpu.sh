#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
export PATH="$HOME/.local/bin:/usr/lib/wsl/lib:$PATH"
if [ -n "${WSL_DISTRO_NAME:-}" ] && ! grep -qi 'microsoft-standard\|wsl2' /proc/sys/kernel/osrelease; then
    echo '请在 Windows 运行 wsl -l -v，确认默认发行版使用 WSL2。' >&2
    exit 1
fi
engine=${TRAINING_ROOT:-"$PWD/../training"}
if [ -z "${TRAINING_ROOT:-}" ] && [ ! -f "$engine/uv.lock" ]; then
    engine="$HOME/microduck-replica/software/training"
fi
if [ ! -f "$engine/uv.lock" ] || [ ! -f "$engine/src/mjlab_microduck/studio_train.py" ]; then
    echo "缺少训练引擎。请完整解压仓库，保留 software/training 或指定 TRAINING_ROOT。详见 docs/local-smoke.md。" >&2
    exit 1
fi
if ! nvidia-smi -L | grep -q GPU; then
    echo '未检测到 NVIDIA GPU，请检查驱动和 WSL2 的 GPU 支持。' >&2
    exit 1
fi
if ! command -v uv >/dev/null; then
    echo '正在为当前用户安装 uv。'
    if command -v curl >/dev/null; then
        installer=$(mktemp)
        trap 'rm -f "$installer"' EXIT
        curl -fsSL https://astral.sh/uv/install.sh -o "$installer"
        UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh "$installer"
    else
        echo '缺少 curl，请先安装 curl 或 uv。' >&2
        exit 1
    fi
fi
engine=$(cd "$engine" && pwd -P)
python="$engine/.venv/bin/python"
if [ -e "$engine/.venv" ] && [ ! -x "$python" ]; then
    echo '已有 .venv 缺少 Linux Python，请检查引擎目录，原环境已保留。' >&2
    exit 1
fi
unset UV_PROJECT_ENVIRONMENT VIRTUAL_ENV
if [ "$engine" = "$(cd .. && pwd -P)/training" ] || [ ! -x "$python" ]; then
    echo '正在准备 Python 3.12 和训练依赖，首次启动请保持网络连接。'
    (cd "$engine" && uv sync --frozen --inexact --python 3.12)
fi
echo "训练引擎 $engine"
echo "GPU 训练记录目录 $PWD/.real-state"
exec "$python" run.py --training-root "$engine" --state-dir "$PWD/.real-state" --port 8094 --open
