"""One loopback OpenSSH tunnel per local Studio. Only fixed installation commands."""
import http.client
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time

from .config import StudioError
from . import ssh_install


def validate(data):
    if not isinstance(data, dict) or set(data) - {"host", "user", "port", "studio_port"}:
        raise StudioError("SSH 连接字段无效")
    host, user = data.get("host"), data.get("user", "")
    if not isinstance(host, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,252}", host):
        raise StudioError("请输入服务器域名、IPv4 或 SSH 配置中的 Host 别名")
    if not isinstance(user, str) or (user and not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}", user)):
        raise StudioError("SSH 用户名无效")
    port, studio = data.get("port"), data.get("studio_port", 18094)
    if port is not None and (type(port) is not int or not 1 <= port <= 65535):
        raise StudioError("SSH 端口应为 1–65535")
    if type(studio) is not int or not 1024 <= studio <= 65535:
        raise StudioError("远端 Studio 端口应为 1024–65535")
    return dict(host=host, user=user, port=port, studio_port=studio)


def command(target, *, install=False):
    port = target["studio_port"]
    args = ["ssh", "-T", "-a", "-x",
            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", "ExitOnForwardFailure=yes", "-o", "ConnectTimeout=10",
            "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
            "-o", "ControlPath=none", "-o", "PermitLocalCommand=no",
            "-o", "ForkAfterAuthentication=no", "-o", "RemoteCommand=none"]
    if install:
        args.extend(["-o", "ClearAllForwardings=yes"])
    else:
        args.extend(["-N", "-n", "-L", f"127.0.0.1:{port}:127.0.0.1:{port}"])
    if target["port"]:
        args.extend(["-p", str(target["port"])])
    if target["user"]:
        args.extend(["-l", target["user"]])
    return [*args, "--", target["host"]]


def check_port(port):
    with socket.socket() as sock:
        if os.name != "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            raise StudioError("本机端口已占用，请在两端使用其他 Studio 端口",409) from None


def ready(port):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        conn.request("GET", "/ssh-ready")
        response = conn.getresponse()
        return response.status == 200 and response.read(64) == b"microduck-ssh-worker-v1"
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def diagnosis(message):
    for fragment, hint in [
        ("REMOTE HOST IDENTIFICATION HAS CHANGED","服务器指纹已变化，请联系管理员核对"),
        ("Host key verification failed","请先在训练主机终端 SSH 登录并核对服务器指纹"),
        ("Permission denied","密钥登录失败，请检查用户名、SSH Agent 与密钥配置"),
        ("Address already in use","本机端口已占用，请在两端使用其他 Studio 端口"),
        ("administratively prohibited","服务器未允许 SSH 本地端口转发"),
        ("Could not resolve","无法解析 SSH 主机，请检查地址或 Host 别名"),
        ("Connection timed out","SSH 连接超时，请检查服务器状态和 SSH 端口"),
    ]:
        if fragment in message:
            return hint
    return "未连上远端训练台，请检查 SSH 登录、远端启动日志和 Studio 端口"


class Tunnel:
    def __init__(self):
        self.lock = threading.RLock()
        self.child = self.log = self.target = None
        self.error = ""
        self.closed = False
        self.stage = ""

    def _stop(self):
        if self.child is not None and self.child.poll() is None:
            self.child.terminate()
            try:
                self.child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()
        if self.log:
            self.log.close()
        self.child = self.log = self.target = None

    def disconnect(self, closing=False):
        with self.lock:
            self.closed |= closing
            self._stop()
            self.error = ""
            return self.status()

    def status(self):
        with self.lock:
            if self.child and self.child.poll() is not None:
                self.error = "SSH 已断开，可重新连接。远端实验状态以服务器为准。"
                self._stop()
            return dict(stage=self.stage, connected=bool(self.child), target=self.target, error=self.error,
                        available=bool(shutil.which("ssh")))

    def deploy(self, data, engine):
        target = validate(data)
        with self.lock:
            if self.stage or self.closed or self.status()["connected"]:
                raise StudioError("请先等待部署完成或断开当前连接", 409)
            if not shutil.which("ssh"):
                raise StudioError("训练主机未安装 OpenSSH 客户端")
            check_port(target["studio_port"])
            self.stage = "准备部署"
            self.error = ""
        def progress(stage):
            with self.lock:
                if self.closed:
                    raise StudioError("本机服务已关闭")
                self.stage = stage
        try:
            token = ssh_install.install(engine, target, command(target, install=True), progress, diagnosis)
            progress("连接远端训练台")
            with self.lock:
                self.stage = ""
                return dict(self.connect(target), worker_token=token)
        finally:
            with self.lock:
                self.stage = ""

    def connect(self, data):
        target = validate(data)
        port = target["studio_port"]
        with self.lock:
            if self.stage or self.closed or self.status()["connected"]:
                raise StudioError("请先断开已有的 SSH 连接",409)
            if not shutil.which("ssh"):
                raise StudioError("训练主机未安装 OpenSSH 客户端")
            check_port(port)
            self.log = tempfile.TemporaryFile()
            try:
                self.child = subprocess.Popen(command(target), stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=self.log, start_new_session=os.name!="nt")
                deadline = time.monotonic()+15
                while self.child.poll() is None and time.monotonic()<deadline:
                    if ready(port) and self.child.poll() is None:
                        self.target, self.error = target, ""
                        return self.status()
                    time.sleep(.35)
                self.log.seek(0)
                raise StudioError(diagnosis(self.log.read(8192).decode(errors="replace")),502)
            finally:
                if not self.target:
                    self._stop()
