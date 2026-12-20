#!/usr/bin/env bash
# Run on the Linux GPU machine, inside the extracted Studio directory.
set -eu
cd "$(dirname "$0")"
umask 077
port=${STUDIO_PORT:-18094}
engine=${TRAINING_ROOT:-"$PWD/../training"}
state=${STUDIO_STATE:-"$HOME/.local/share/onerobot-studio"}
mkdir -p "$state"
command -v uv >/dev/null || { echo '需要先安装 uv，并确保终端中可以运行 uv。'; exit 1; }
nvidia-smi -L
test -f "$engine/uv.lock" || { echo '请设置 TRAINING_ROOT 指向训练引擎。'; exit 1; }
lock="$state/worker.pid"
if test -s "$lock" && kill -0 "$(cat "$lock")" 2>/dev/null; then
  echo "服务已启动，PID $(cat "$lock")。查看令牌可运行 cat \"$state/worker.token\""
  exit 1
fi
(cd "$engine" && uv sync --frozen --python 3.12)
python="$engine/.venv/bin/python"
"$python" -c 'import socket,sys;s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);s.bind(("127.0.0.1",int(sys.argv[1])))' "$port"
if ! test -s "$state/worker.token"; then
  "$python" -c 'import secrets;print(secrets.token_urlsafe(32))' > "$state/worker.token"
fi
chmod 600 "$state/worker.token"
export STUDIO_ACCESS_TOKEN="$(cat "$state/worker.token")"
nohup "$python" -u run.py --ssh-worker --port "$port" --state-dir "$state" --training-root "$engine" </dev/null >>"$state/worker.log" 2>&1 &
pid=$!
echo "$pid" > "$lock"
for _ in {1..90}; do
  kill -0 "$pid" 2>/dev/null || { tail -12 "$state/worker.log"; exit 1; }
  if "$python" -c 'import http.client,sys;c=http.client.HTTPConnection("127.0.0.1",int(sys.argv[1]),timeout=1);c.request("GET","/ssh-ready");assert c.getresponse().read()==b"microduck-ssh-worker-v1"' "$port" 2>/dev/null; then
    echo "远端 Studio 已启动，端口 $port，PID $pid"
    test "${STUDIO_HIDE_TOKEN:-}" = 1 || echo "登录令牌（仅在自己的终端查看）：$STUDIO_ACCESS_TOKEN"
    echo "状态目录 $state"
    exit 0
  fi
  sleep 1
done
echo "服务尚未就绪，请检查 $state/worker.log"
exit 1
