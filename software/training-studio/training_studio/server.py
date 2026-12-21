"""Loopback-first HTTP API, with explicit host/origin and file containment."""
import hmac
import tempfile
import shutil
import ipaddress
import json
import mimetypes
import re
import socket
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .config import StudioError
from . import remote, worker_package, robots, choreography, language, exploration


_robot_lock = threading.Lock()


def robot_data(root, kind, folder=None):
    python = root / ".venv/bin/python"
    if not python.is_file():
        python = root / ".venv/Scripts/python.exe"
    if not python.is_file():
        raise StudioError("未找到训练引擎虚拟环境，请检查训练目录", 503)
    with _robot_lock:
        try:
            return subprocess.run(
                [str(python), str(Path(__file__).with_name("robot_export.py")), str(root), kind, *([str(folder)] if folder else [])],
                capture_output=True, check=True, timeout=90).stdout
        except (OSError, subprocess.SubprocessError):
            raise StudioError("机械模型生成失败，请检查 robot_walk.xml、网格和训练环境依赖", 503) from None


def choreograph(service, payload):
    mode = payload.get("mode", "auto")
    if mode not in ("auto","explore","imitate"):
        raise StudioError("未知教学模式")
    if mode == "explore" or (mode == "auto" and re.search("倒立|头朝下|头撑地|头顶地|起身|恢复站立|站起来|爬起来|站回去", str(payload.get("prompt")))):
        return exploration.select_goal(payload)
    try:
        if payload.get("model") or payload.get("provider", "template") != "template":
            spec = language.interpret(payload.get("model"), payload.get("prompt"), payload.get("previous"), payload)
        else:
            spec = choreography.plan(payload.get("prompt"), payload.get("previous"))
    except ValueError as exc:
        raise StudioError(str(exc)) from None
    root = service.training_root
    key = payload.get("robot_id")
    folder = robots.lookup(service, key)[0] if key else root / "src/mjlab_microduck/robot/microduck"
    python = root / ".venv/bin/python"
    if not python.is_file():
        python = root / ".venv/Scripts/python.exe"
    with _robot_lock:
        try:
            proc = subprocess.run([str(python), str(Path(choreography.__file__)), str(root),
                                   str(folder / "robot_walk.xml")], input=json.dumps(spec).encode(),
                                  capture_output=True, check=True, timeout=30)
            result = json.loads(proc.stdout)
        except (OSError, subprocess.SubprocessError, ValueError):
            raise StudioError("编舞需要可用的本地 MuJoCo 训练环境和行走模型", 503) from None
    if "error" in result:
        raise StudioError(result["error"])
    result["robot_id"] = key
    return result


def safe_file(root, relative):
    if not isinstance(relative, str) or "\\" in relative or ":" in relative or relative.startswith("/") or any(part in ("", ".", "..") for part in relative.split("/")):
        raise StudioError("禁止访问此路径", 403)
    root = Path(root).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise StudioError("禁止访问此路径", 403)
    if not path.is_file():
        raise StudioError("未找到文件", 404)
    return path


def is_loopback(host):
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class StudioHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    tunnel = None

    def server_close(self):
        if self.tunnel:
            self.tunnel.disconnect(closing=True)
        super().server_close()


def create_server(service, host="127.0.0.1", port=8093, *, web_root=None, shared_root=None, token=None, ssh_worker=False):
    if ssh_worker and (host != "127.0.0.1" or not token):
        raise StudioError("远端运行模式需要回环地址和访问令牌",403)
    controller = is_loopback(host) and not ssh_worker
    if not is_loopback(host) and not token:
        raise StudioError("非回环监听必须配置访问令牌（--token 或 STUDIO_ACCESS_TOKEN）。", 403)
    here = Path(__file__).resolve().parent.parent
    web_root = Path(web_root or here / "web").resolve()
    shared_root = Path(shared_root or here.parent / "studio" / "web").resolve()
    allowed_hosts = {"localhost", "127.0.0.1", "::1"}
    if not is_loopback(host):
        allowed_hosts.update({host.lower(), socket.gethostname().lower(), socket.getfqdn().lower()})
        try:
            allowed_hosts.update(a[4][0].lower() for a in socket.getaddrinfo(socket.gethostname(), None))
        except socket.gaierror:
            pass

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "MicroduckTrainingStudio/1"

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def log_message(self, fmt, *args):
            # Avoid exposing access tokens, file paths or user payloads in HTTP logs.
            pass

        def _headers(self, code, content_type, length, extra=None):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'sha256-iPcDvAuliaRrhvDxfMXLBSsTjj9Ltu/Gnz87vbMIGjE='; worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()

        def _json(self, code, data):
            body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self._headers(code, "application/json; charset=utf-8", len(body))
            if self.command != "HEAD":
                self.wfile.write(body)

        def _check_request(self, api):
            hosts = self.headers.get_all("Host", [])
            if len(hosts) != 1:
                raise StudioError("Host 请求头无效", 403)
            raw_host = hosts[0]
            try:
                parsed = urlsplit("http://" + raw_host)
                actual_port = parsed.port or 80
                valid = (parsed.hostname or "").lower() in allowed_hosts and actual_port == self.server.server_address[1]
                if parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
                    valid = False
            except ValueError:
                valid = False
            if not valid:
                raise StudioError("Host 不被允许", 403)
            origin = self.headers.get("Origin")
            if origin and origin != "http://" + raw_host:
                raise StudioError("禁止跨站请求", 403)
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                raise StudioError("禁止跨站请求", 403)
            if api and token:
                supplied = self.headers.get("X-Studio-Token", "")
                if not hmac.compare_digest(supplied.encode("utf-8"), token.encode("utf-8")):
                    raise StudioError("访问令牌缺失或不正确", 401)

        def _payload(self):
            if self.headers.get("Transfer-Encoding"):
                raise StudioError("不支持分块请求正文")
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise StudioError("Content-Length 无效") from None
            if not 0 <= length <= 100000:
                raise StudioError("请求正文不得超过 100000 字节")
            if length and self.headers.get_content_type() != "application/json":
                raise StudioError("请求正文必须是 application/json")
            try:
                def invalid_constant(value):
                    raise ValueError(value)
                data = json.loads(self.rfile.read(length).decode("utf-8"), parse_constant=invalid_constant) if length else {}
            except (ValueError, UnicodeError, RecursionError):
                raise StudioError("请求正文不是有效 JSON") from None
            if not isinstance(data, dict):
                raise StudioError("请求正文必须是 JSON 对象")
            return data

        def _file(self, path, *, artifact=False):
            mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if path.suffix.lower() in (".js", ".mjs"):
                mime = "text/javascript"
            size = path.stat().st_size
            start, end, status = 0, max(0, size - 1), 200
            extra = {"Accept-Ranges": "bytes"}
            range_header = self.headers.get("Range")
            if range_header:
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
                if not match or (not match[1] and not match[2]) or size == 0:
                    raise StudioError("Range 请求无效")
                if match[1]:
                    start = int(match[1])
                    end = min(int(match[2]) if match[2] else size - 1, size - 1)
                else:
                    start = max(0, size - int(match[2]))
                if start > end or start >= size:
                    raise StudioError("Range 超出文件范围")
                status = 206
                extra["Content-Range"] = f"bytes {start}-{end}/{size}"
            if artifact and mime not in ("video/mp4", "image/svg+xml"):
                extra["Content-Disposition"] = f'attachment; filename="{path.name}"'
            length = 0 if size == 0 else end - start + 1
            self._headers(status, mime, length, extra)
            if self.command != "HEAD":
                with path.open("rb") as source:
                    source.seek(start)
                    remaining = length
                    while remaining:
                        data = source.read(min(65536, remaining))
                        if not data:
                            break
                        self.wfile.write(data)
                        remaining -= len(data)

        def _dispatch(self):
            parsed = urlsplit(self.path)
            path = unquote(parsed.path)
            if parsed.scheme or parsed.netloc or (parsed.query and path != "/api/schema"):
                raise StudioError("请求路径无效")
            if "\x00" in path:
                raise StudioError("请求路径无效")
            api = path.startswith("/api/")
            self._check_request(api)
            method = self.command
            if path == "/ssh-ready" and ssh_worker and method == "GET":
                data = b"microduck-ssh-worker-v1"
                self._headers(200, "text/plain", len(data))
                return self.wfile.write(data)
            if path.startswith("/api/ssh/"):
                if not controller or not is_loopback(self.client_address[0]):
                    raise StudioError("请在本地 Studio 管理 SSH",403)
                if path == "/api/ssh/status" and method == "GET":
                    return self._json(200, self.server.tunnel.status())
                if method != "POST" or not self.headers.get("Origin"):
                    raise StudioError("仅允许从本机训练台操作 SSH",403)
                config = self._payload()
                if path == "/api/ssh/deploy":
                    return self._json(200, self.server.tunnel.deploy(config, service.training_root))
                if path == "/api/ssh/connect":
                    return self._json(200, self.server.tunnel.connect(config))
                if path == "/api/ssh/disconnect":
                    return self._json(200, self.server.tunnel.disconnect())
                if path == "/api/ssh/package":
                    with tempfile.TemporaryFile() as f:
                        worker_package.build(service.training_root, f)
                        self._headers(200, "application/zip", f.tell(), {
                            "Content-Disposition": 'attachment; filename="microduck-remote.zip"'})
                        f.seek(0)
                        return shutil.copyfileobj(f, self.wfile)
                raise StudioError("未找到 SSH 操作",404)
            if method in ("GET", "HEAD"):
                robot = re.fullmatch(r"/api/robot/(?:([0-9a-f]{32})/)?(info|urdf|mjcf|glb)", path)
                if robot:
                    key, kind = robot.groups()
                    folder = robots.lookup(service, key)[0] if key else None
                    data = robot_data(service.training_root, kind, folder)
                    if kind == "info":
                        return self._json(200, json.loads(data))
                    mime, ext = ("model/gltf-binary", "glb") if kind == "glb" else ("application/zip", "zip")
                    self._headers(200, mime, len(data), {
                        "Content-Disposition": f'attachment; filename="microduck-{kind}.{ext}"'})
                    if method != "HEAD":
                        self.wfile.write(data)
                    return
                if path == "/api/state":
                    return self._json(200, dict(service.state(), ssh_worker=ssh_worker, ssh_controller=controller))
                if path == "/api/environment":
                    return self._json(200, service.refresh_environment())
                if path == "/api/resources":
                    return self._json(200, service.resources())
                if path == "/api/schema":
                    recipe = (parse_qs(parsed.query).get("recipe") or [None])[0]
                    query = parse_qs(parsed.query)
                    task = query.get("task", [None])[0]
                    if task:
                        try:
                            hold = float(query.get("hold", [.5])[0])
                        except ValueError:
                            raise StudioError("倒立保持时间无效") from None
                        if not .2 <= hold <= 3:
                            raise StudioError("倒立保持时间超出范围")
                        return self._json(200, service.schema(recipe, task, hold))
                    return self._json(200, service.schema(recipe))
                match = re.fullmatch(r"/api/runs/([a-f0-9]{12})", path)
                if match:
                    return self._json(200, service.get_run(match[1]))
                match = re.fullmatch(r"/api/artifacts/([^/]+)/(.+)", path)
                if match:
                    return self._file(service.artifact_path(match[1], match[2]), artifact=True)
                if api:
                    raise StudioError("未找到 API", 404)
                if path.startswith("/shared/"):
                    relative = path[len("/shared/"):]
                    if relative not in ("duck3d.js", "model-worker.js") and not relative.startswith(("vendor/", "model/")):
                        raise StudioError("未找到共享资源", 404)
                    return self._file(safe_file(shared_root, relative))
                return self._file(safe_file(web_root, "index.html" if path == "/" else path.lstrip("/")))
            if method == "POST":
                if path == "/api/robot/step":
                    if self.headers.get("Transfer-Encoding") or self.headers.get_content_type() != "application/octet-stream":
                        raise StudioError("请选择 STEP 文件", 415)
                    length = self.headers.get("Content-Length", "")
                    if not re.fullmatch("[0-9]{1,8}", length) or not 1 <= int(length) <= 50000000:
                        raise StudioError("STEP 文件大小需在 50 MB 以内", 413)
                    return self._json(201, robots.convert(service, self.rfile.read(int(length))))
                payload = self._payload()
                if path == "/api/choreography/test":
                    language.interpret(payload.get("model"), "只点头一次，持续 3 秒", settings=payload)
                    return self._json(200, {"ok":True})
                if path == "/api/choreography/models":
                    return self._json(200, {"models":language.models()})
                if path == "/api/choreography":
                    clip = choreograph(service, payload)
                    return self._json(200, dict(clip, motion=service.remember_motion(clip)))
                if path == "/api/robot/build":
                    return self._json(201, robots.convert(service, payload))
                if path == "/api/catalog/refresh":
                    if payload:
                        raise StudioError("更新目录不接受参数")
                    return self._json(200, {"started": service.catalog.refresh()})
                if path == "/api/runs/delete":
                    return self._json(200, service.delete_runs(payload))
                match = re.fullmatch(r"/api/runs/([a-f0-9]{12})/hardware-check", path)
                if match:
                    return self._json(200, service.hardware_check(match[1], payload))
                match = re.fullmatch(r"/api/runs/([a-f0-9]{12})/checkpoint/delete", path)
                if match:
                    return self._json(200, service.delete_checkpoint(match[1], payload))
                if path == "/api/runs":
                    return self._json(201, {"run": service.create_run(payload)})
                match = re.fullmatch(r"/api/runs/([a-f0-9]{12})/(pause|resume|stop|evaluate|export)", path)
                if match:
                    run_id, action = match.groups()
                    if action in ("pause", "stop"):
                        if payload:
                            raise StudioError("此操作不接受额外参数")
                        run = getattr(service, action)(run_id)
                    elif action == "resume":
                        run = service.resume(run_id, payload)
                    else:
                        run = service.operate(run_id, action, payload)
                    return self._json(200, {"run": run})
            raise StudioError("未找到 API 或操作", 404)

        def _handle(self):
            try:
                self._dispatch()
            except StudioError as exc:
                data = {"error": exc.error}
                if exc.detail is not None:
                    data["detail"] = exc.detail
                self.close_connection = True
                self._json(exc.status, data)
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                self.close_connection = True
            except (OSError, ValueError):
                self.close_connection = True
                self._json(400, {"error": "请求处理失败，请查看任务状态与本地文件。"})

        do_GET = _handle
        do_HEAD = _handle
        do_POST = _handle
        do_OPTIONS = _handle

    server = StudioHTTPServer((host, port), Handler)
    if controller:
        server.tunnel = remote.Tunnel()
    return server
