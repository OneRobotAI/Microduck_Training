"""Fixed remote installer. Only a validated numeric port enters the shell."""
import re
import shlex
import subprocess
import tempfile

from . import worker_package
from .config import StudioError

_SETUP = """
set -eu
umask 077
export PATH="$HOME/.local/bin:$PATH"
base="$HOME/.local/share/onerobot-ssh/$1"
mkdir -p "$base"
cd "$base"
export STUDIO_PORT="$1" STUDIO_STATE="$base/state"
unset TRAINING_ROOT VIRTUAL_ENV UV_PROJECT_ENVIRONMENT
command -v flock >/dev/null || exit 41
exec 9>install.lock
flock -n 9 || exit 42
if test -s state/worker.pid && kill -0 "$(cat state/worker.pid)" 2>/dev/null; then
    exit 43
fi
"""
_UPLOAD = _SETUP + """
command -v uv >/dev/null || exit 44
command -v unzip >/dev/null || exit 45
nvidia-smi -L | grep -q GPU || exit 46
stage=$(mktemp -d ./upload.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
cat >"$stage/source.zip"
unzip -q "$stage/source.zip" -d "$stage"
test -f "$stage/microduck-remote/software/training-studio/ssh-worker.sh"
if test -e app; then
    cmp -s source.zip "$stage/source.zip" || exit 47
else
    mv "$stage/source.zip" source.zip
    mv -T "$stage/microduck-remote" app
fi
"""
_START = _SETUP + """
STUDIO_HIDE_TOKEN=1 bash app/software/training-studio/ssh-worker.sh 9>&- >install.log 2>&1 || exit 48
cat state/worker.token
"""
_ERRORS = {
    41: "服务器缺少 flock，请安装 util-linux",
    42: "服务器正在部署，请稍后重试",
    43: "远端服务已运行，请直接连接 SSH",
    44: "服务器缺少 uv，请安装到 PATH 或 ~/.local/bin",
    45: "服务器缺少 unzip",
    46: "服务器未检测到 NVIDIA GPU，请检查驱动和实例配置",
    47: "此端口已部署其他版本，已保留原目录。请换端口部署或手动升级",
    48: "依赖安装或启动失败，请查看远端部署目录中的 install.log 和 state/worker.log",
}


def install(engine, target, args, progress, diagnosis):
    port = target["studio_port"]
    def run(script, source, timeout):
        cmd = [*args, shlex.join(["bash", "-c", script, "studio", str(port)])]
        try:
            result = subprocess.run(cmd, stdin=source,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise StudioError("部署超时，请检查服务器日志与进程状态", 504) from None
        if result.returncode:
            msg = _ERRORS.get(result.returncode, "远端命令失败，请检查 Bash、目录权限和磁盘空间")
            if result.returncode == 255:
                msg = diagnosis(result.stderr.decode(errors="replace"))
            raise StudioError(msg, 502)
        return result.stdout

    progress("打包训练引擎和 Studio")
    with tempfile.TemporaryFile() as bundle:
        worker_package.build(engine, bundle)
        bundle.seek(0)
        progress("检查 GPU、上传并解压运行包")
        run(_UPLOAD, bundle, 600)
    progress("安装锁定依赖并启动远端 Studio，首次安装可能需要数分钟")
    lines = run(_START, subprocess.DEVNULL, 3600).strip().splitlines()
    if not lines or not re.fullmatch(rb"[A-Za-z0-9_-]{43}", lines[-1]):
        raise StudioError("未能读取访问令牌，请检查远端服务状态", 502)
    return lines[-1].decode("ascii")
