"""Start with: python run.py --demo --port 8093 (Python 3.12, stdlib only)."""
import argparse
import http.client
import json
import shutil
import subprocess
import os
import signal
import sys
import threading
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from training_studio.config import StudioError  # noqa: E402
from training_studio.server import create_server  # noqa: E402
from training_studio.service import StudioService  # noqa: E402


def open_studio(url):
    if os.environ.get("WSL_DISTRO_NAME") and shutil.which("explorer.exe"):
        try:
            subprocess.Popen(["explorer.exe", url])
            return
        except OSError:
            pass
    webbrowser.open(url)


def existing_console(port):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", "/api/state")
        response = conn.getresponse()
        if response.status != 200:
            raise StudioError("端口已占用，请检查该端口上的服务或直接在浏览器访问。")
        state = json.loads(response.read())
        if not isinstance(state, dict) or not state.get("ssh_controller"):
            raise StudioError("此端口没有可用的 SSH 控制台。")
        return state.get("mode")
    except ConnectionRefusedError:
        return None
    except (ValueError, http.client.HTTPException, OSError) as exc:
        raise StudioError("端口检查失败，请检查已启动的 Studio。") from exc
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Microduck Training Studio · 本地可视化训练")
    parser.add_argument("--demo", action="store_true", help="演示子进程、合成曲线与文本检查点，无需 GPU")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8093)
    parser.add_argument("--state-dir", type=Path, default=HERE / "state")
    parser.add_argument("--training-root", type=Path, default=HERE.parent / "training")
    parser.add_argument("--token", default=os.environ.get("STUDIO_ACCESS_TOKEN"), help="非回环监听必填；API 使用 X-Studio-Token")
    parser.add_argument("--ssh-worker", action="store_true", help="SSH 远端训练服务，仅监听回环地址，必须设置令牌")
    parser.add_argument("--open", action="store_true", help="在浏览器中打开界面")
    parser.add_argument("--open-ssh", action="store_true", help="直接打开本机 SSH 训练页面")
    args = parser.parse_args()
    if args.open_ssh:
        if args.host != "127.0.0.1" or args.ssh_worker:
            parser.error("--open-ssh 仅供本地控制台使用")
        args.open = True
        if os.environ.get("TRAINING_ROOT"):
            args.training_root = Path(os.environ["TRAINING_ROOT"])
    if not 0 <= args.port <= 65535:
        parser.error("端口必须在 0–65535 之间")
    if args.ssh_worker and (args.host != "127.0.0.1" or not args.token):
        parser.error("SSH 远端服务必须监听 127.0.0.1 并设置 STUDIO_ACCESS_TOKEN")
    service = None
    server = None
    try:
        suffix = "/#/remote" if args.open_ssh else ""
        if args.open and args.port and args.host == "127.0.0.1" and not args.ssh_worker and not args.token:
            mode = existing_console(args.port)
            if mode:
                if mode != ("demo" if args.demo else "real"):
                    raise StudioError("端口已被另一种模式的 Studio 占用。")
                print("打开已运行的 Studio，沿用该服务的训练目录。")
                open_studio(f"http://127.0.0.1:{args.port}{suffix}")
                return
        service = StudioService(args.state_dir, args.training_root, demo=args.demo)
        server = create_server(service, args.host, args.port, token=args.token, ssh_worker=args.ssh_worker)
        service.catalog.start()
        url_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
        url = f"http://{url_host}:{server.server_address[1]}"
        print(f"Microduck Training Studio · {'DEMO 合成演示' if args.demo else '真实训练'} · {url}", flush=True)
        print("关闭浏览器不会结束训练；关闭本服务会停止其拥有的子进程并保留已保存检查点。", flush=True)
        if args.token:
            print("已启用访问令牌；请在界面中输入令牌（保存在当前浏览器会话）。", flush=True)
        if args.open:
            open_studio(url + suffix)

        def shutdown(_signum, _frame):
            threading.Thread(target=server.shutdown, daemon=True).start()

        signal.signal(signal.SIGINT, shutdown)
        signal.signal(signal.SIGTERM, shutdown)
        server.serve_forever(poll_interval=0.25)
    except StudioError as exc:
        parser.exit(2, f"{exc.error}\n")
    except OSError as exc:
        parser.exit(2, f"服务启动失败：{exc}\n")
    finally:
        if server:
            server.server_close()
        if service:
            service.shutdown()


if __name__ == "__main__":
    main()
