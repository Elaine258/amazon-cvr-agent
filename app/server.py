import argparse
import json
import logging
import os
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .config import ROOT, load_env_file, load_model
from .service import Conflict, Workbench
from .storage import encode


STATIC_ROOT = Path(__file__).resolve().parent / "static"
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", "application/javascript; charset=utf-8")}


@contextmanager
def database_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(path.suffix + ".lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("该数据库正由另一个服务进程使用。") from exc
        yield


class WorkbenchServer(ThreadingHTTPServer):
    def __init__(self, port, workbench):
        super().__init__(("127.0.0.1", port), Handler)
        self.workbench = workbench


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _reply(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, status, value):
        self._reply(status, encode(value).encode("utf-8"), "application/json; charset=utf-8")

    def _check_host(self):
        host = self.headers.get("Host", "").lower()
        port = self.server.server_port
        if host not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            self._json(403, {"error": "请使用本地访问地址。"})
            return False
        return True

    def do_GET(self):
        if not self._check_host():
            return
        path = urlsplit(self.path).path
        if path == "/api/state":
            self._json(200, self.server.workbench.state())
        elif path in ASSETS:
            filename, content_type = ASSETS[path]
            self._reply(200, (STATIC_ROOT / filename).read_bytes(), content_type)
        elif path == "/favicon.ico":
            self._reply(204, b"", "image/x-icon")
        else:
            self._json(404, {"error": "未找到请求的资源。"})

    def _read_payload(self):
        size = int(self.headers.get("Content-Length", "0"))
        if size <= 0 or size > 16000 or self.headers.get_content_type() != "application/json":
            raise ValueError("请求须为 JSON 对象，且不得超过 16 KB。")
        body = json.loads(self.rfile.read(size))
        if not isinstance(body, dict):
            raise ValueError("请求须为 JSON 对象。")
        return body

    def do_POST(self):
        if not self._check_host():
            return
        origin = self.headers.get("Origin")
        if origin is not None and origin != "http://" + self.headers["Host"]:
            self._json(403, {"error": "请从本工作台提交请求。"})
            return
        path = urlsplit(self.path).path
        workbench = self.server.workbench
        try:
            body = self._read_payload()
            kinds = {"/api/diagnose": "manual", "/api/advance": "advance", "/api/monitor": "monitor"}
            if path in kinds:
                self._json(202, {"job": workbench.submit(kinds[path], body.get("asin"))})
            elif path == "/api/settings":
                self._json(200, {"ok": True, "settings": workbench.change_settings(body)})
            elif path == "/api/decision":
                workbench.decide(body.get("id"), body.get("choice"), body.get("note", ""))
                self._json(200, {"ok": True})
            else:
                self._json(404, {"error": "未找到请求的资源。"})
        except Conflict as exc:
            self._json(409, {"error": str(exc)})
        except LookupError as exc:
            self._json(404, {"error": str(exc)})
        except (UnicodeError, json.JSONDecodeError, OverflowError):
            self._json(400, {"error": "请求中包含无效数据。"})
        except ValueError as exc:
            self._json(400, {"error": str(exc)})


def main():
    load_env_file()
    parser = argparse.ArgumentParser(description="亚马逊商品转化异常诊断工作台 · 本地模拟")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "workbench.sqlite3")
    parser.add_argument("--seed", type=int, help="新数据库的随机种子，默认为 42")
    parser.add_argument("--initial-cycle", type=int, help="新数据库的起始周期，默认为 12")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("--port 必须在 0 至 65535 之间")
    if args.initial_cycle is not None and not 1 <= args.initial_cycle <= 10000:
        parser.error("--initial-cycle 必须在 1 至 10000 之间")
    logging.basicConfig(level=logging.INFO)
    model, model_error = load_model()
    try:
        db = args.db.resolve()
        with database_lock(db):
            workbench = Workbench(db, model, model_error, seed=args.seed, initial_cycle=args.initial_cycle)
            with WorkbenchServer(args.port, workbench) as server:
                print(f"模拟经营工作台 http://127.0.0.1:{server.server_port}  [{workbench.model_mode}]", flush=True)
                workbench.submit("monitor")
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
    except (ValueError, OSError) as exc:
        parser.exit(1, f"服务启动失败：{exc}\n")


if __name__ == "__main__":
    main()
