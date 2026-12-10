"""Start and stop the workbench owned by the Windows launch scripts."""

import ctypes
import hashlib
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import ExitStack, contextmanager
from ctypes import wintypes
from http.client import HTTPConnection, HTTPException
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DEFAULT_PORT = 8080
START_TIMEOUT = 30
STOP_TIMEOUT = 90
_MISSING_OBJECT = 2
_WAIT_TIMEOUT = 258
_EVENT_ACCESS = 0x00100002  # SYNCHRONIZE | EVENT_MODIFY_STATE
_PROJECT_ID = hashlib.sha256(os.fsencode(os.path.normcase(str(ROOT)))).hexdigest()[:24]


class WindowsEvents:
    def __init__(self, port=DEFAULT_PORT):
        self.scope = _PROJECT_ID if port == DEFAULT_PORT else f"{_PROJECT_ID}-{port}"
        api = self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.CreateEventW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
        api.CreateEventW.restype = wintypes.HANDLE
        api.OpenEventW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
        api.OpenEventW.restype = wintypes.HANDLE
        api.SetEvent.argtypes = (wintypes.HANDLE,)
        api.SetEvent.restype = wintypes.BOOL
        api.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        api.WaitForSingleObject.restype = wintypes.DWORD
        api.CloseHandle.argtypes = (wintypes.HANDLE,)
        api.CloseHandle.restype = wintypes.BOOL

    @contextmanager
    def handle(self, suffix, *, create=False):
        name = f"Local\\AmazonCVRAgent-{self.scope}-{suffix}"
        if create:
            handle = self.api.CreateEventW(None, True, False, name)
        else:
            handle = self.api.OpenEventW(_EVENT_ACCESS, False, name)
        try:
            if not handle and (create or ctypes.get_last_error() != _MISSING_OBJECT):
                raise ctypes.WinError(ctypes.get_last_error())
            yield handle
        finally:
            if handle:
                self.api.CloseHandle(handle)

    def signal(self, handle):
        if not self.api.SetEvent(handle):
            raise ctypes.WinError(ctypes.get_last_error())

    def wait(self, handle, milliseconds):
        outcome = self.api.WaitForSingleObject(handle, milliseconds)
        if outcome == 0:
            return True
        if outcome == _WAIT_TIMEOUT:
            return False
        raise ctypes.WinError(ctypes.get_last_error())


@contextmanager
def lifecycle_lock(prefix):
    import msvcrt

    DATA.mkdir(exist_ok=True)
    with (DATA / f"{prefix}.lock").open("a+b") as file:
        file.seek(0)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise ValueError("正在执行另一次启动或关闭操作，请稍后重试。") from exc
        yield


def check_config():
    if not (ROOT / ".env").is_file():
        raise ValueError("缺少项目根目录的 .env。请按 .env.example 填写模型配置。")
    from . import config, server

    for filename, _ in server.ASSETS.values():
        if not (server.STATIC_ROOT / filename).is_file():
            raise ValueError(f"缺少工作台文件 app/static/{filename}。")
    with sqlite3.connect(":memory:") as db:
        db.execute("SELECT json_extract('{}', '$.probe')")
    if sqlite3.sqlite_version_info < (3, 35, 0):
        raise ValueError("SQLite 3.35 或更高版本是必需的。")
    try:
        config.load_env_file()
    except UnicodeError:
        raise ValueError(".env 必须使用 UTF-8 编码。") from None
    os.environ["DIAGNOSIS_MODE"] = "llm"
    model, error = config.load_model()
    if model is None:
        raise ValueError(error or "真实模型配置不可用。")
    vision, error = config.load_vision()
    if error:
        raise ValueError(error)
    debug = config.load_debug_flag()
    model_name = model._reply_identifier(model.name, model._private_values) or "已配置"
    private_values = model._private_values + (vision._private_values if vision else ())
    configured_vision = vision.name if vision else os.getenv("VISION_MODEL", "qwen3.8-flash").strip()
    vision_name = model._reply_identifier(configured_vision, private_values) or "未配置"
    vision_status = f"{vision_name}（{'开启' if vision else '关闭'}）"
    status = f"主模型：{model_name} | 视觉模型：{vision_status} | Debug：{'开启' if debug else '关闭'} | 运行模式：llm"
    return status, private_values


def configured_port():
    try:
        port = int(os.environ.get("CVR_LOCAL_PORT", DEFAULT_PORT))
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise ValueError("CVR_LOCAL_PORT 必须是 1 至 65535 之间的整数。")
    return port


def check_port(port):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            probe.bind(("127.0.0.1", port))
    except OSError:
        raise ValueError(f"端口 {port} 已被占用或不可用。现有进程仍在运行。") from None


def ready_http(port):
    connection = HTTPConnection("127.0.0.1", port, timeout=0.5)
    try:
        connection.request("GET", "/")
        return connection.getresponse().status == 200
    except (OSError, HTTPException):
        return False
    finally:
        connection.close()


def startup_failure(returncode, private_values, log_path):
    reason = next((line for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines()
                   if line.startswith(("服务启动失败：", "操作失败：", "Python 环境缺少"))), "")
    for value in sorted(private_values, key=len, reverse=True):
        reason = reason.replace(value, "<redacted>")
    if reason:
        return f"{reason[:500]}（退出码 {returncode}）"
    return f"工作台进程提前退出（退出码 {returncode}）。具体原因见 data/{log_path.name}。"


def start(events, port, prefix):
    with lifecycle_lock(prefix), events.handle("stop") as existing:
        if existing:
            print("状态：本项目服务已启动或正在启动。")
            return
        models_status, private_values = check_config()
        check_port(port)
        log_path = DATA / f"{prefix}.log"
        url = f"http://127.0.0.1:{port}/"
        print(f"{models_status} | 状态：正在启动", flush=True)
        command = [sys.executable, "-B", "-X", "utf8", "-m", "app.windows_launcher",
                   "_serve", "--port", str(port)]
        if db := os.environ.get("CVR_LOCAL_DB"):
            command.extend(("--db", db))
        with events.handle("stop", create=True) as stop_signal, events.handle("ready", create=True) as ready:
            with events.handle("done", create=True), log_path.open("wb") as log:
                process = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                                           stdout=log, stderr=subprocess.STDOUT,
                                           creationflags=subprocess.CREATE_NO_WINDOW)
                deadline = time.monotonic() + START_TIMEOUT
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        raise ValueError(startup_failure(process.returncode, private_values, log_path))
                    if events.wait(ready, 150):
                        if ready_http(port):
                            break
                        time.sleep(0.05)
                else:
                    events.signal(stop_signal)
                    raise ValueError(f"等待工作台就绪超时。具体原因见 data/{log_path.name}。")
        print(f"{models_status} | 状态：运行中\n{url}")
        try:
            os.startfile(url)
        except OSError:
            raise ValueError(f"服务已启动，但 Windows 无法打开默认浏览器。请访问 {url}") from None


def stop(events, prefix):
    with lifecycle_lock(prefix), events.handle("stop") as stop_signal, events.handle("done") as done:
        if not stop_signal or not done:
            print("状态：没有由本项目 start.bat 启动的服务。")
            return
        print("状态：正在关闭，已在执行的诊断可先完成。", flush=True)
        events.signal(stop_signal)
        if not events.wait(done, STOP_TIMEOUT * 1000):
            raise ValueError(f"等待服务退出超时。已保留关闭请求，具体状态见 data/{prefix}.log。")
        print("状态：本项目服务已关闭。")


def serve(events):
    from .server import main as run_server

    with ExitStack() as stack:
        stop_signal, ready, done = (stack.enter_context(events.handle(suffix)) for suffix in ("stop", "ready", "done"))
        if not all((stop_signal, ready, done)):
            raise ValueError("没有有效的工作台启动上下文。")

        def on_ready(server):
            def watch_stop():
                events.wait(stop_signal, 0xFFFFFFFF)
                while True:
                    with server.workbench.store.connect() as db:
                        active = db.execute("SELECT 1 FROM jobs WHERE status IN ('queued', 'running')").fetchone()
                    if not active:
                        break
                    time.sleep(0.2)
                server.shutdown()

            threading.Thread(target=watch_stop, daemon=True).start()
            events.signal(ready)

        try:
            del sys.argv[1]
            run_server(on_ready=on_ready)
        finally:
            events.signal(done)


def main():
    if os.name != "nt":
        raise SystemExit("此启动器支持 Windows。其他平台可运行 python -m app.server。")
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command not in {"start", "stop", "_serve"}:
        raise SystemExit("请使用 start.bat 或 stop.bat。")
    try:
        port = configured_port()
        events = WindowsEvents(port)
        prefix = "local-launch" if port == DEFAULT_PORT else f"local-launch-{port}"
        if command == "start":
            start(events, port, prefix)
        elif command == "stop":
            stop(events, prefix)
        else:
            serve(events)
    except ImportError as exc:
        raise SystemExit(f"Python 环境缺少依赖模块 {exc.name or '(unknown)'}。") from None
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise SystemExit(f"操作失败：{exc}") from None


if __name__ == "__main__":
    main()
