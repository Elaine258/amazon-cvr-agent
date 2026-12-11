import argparse
import json
import logging
import os
import re
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .config import ROOT, load_debug_flag, load_env_file, load_model, load_vision
from .service import Conflict, Workbench
from .storage import encode
from .vision import MAX_UPLOAD_JSON_BYTES, asset_path


STATIC_ROOT = Path(__file__).resolve().parent / "static"
REFERENCE_IMAGE_ROOT = ROOT / "data" / "product-images" / "reference"
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", "application/javascript; charset=utf-8")}
DEBUG_PATH = re.compile(r"/api/diagnoses/([0-9]{1,18})/debug")
VISION_DEBUG_PATH = re.compile(r"/api/vision/comparisons/(vision-[a-f0-9]{32})/(debug|images/(historical|current))")
REFERENCE_IMAGE_PATH = re.compile(r"/product-images/(SIM[0-9]{7})\.jpg")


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

    def _reply(self, status, body, content_type, *, attachment=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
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
        url = urlsplit(self.path)
        path = url.path
        workbench = self.server.workbench
        if path == "/api/state":
            self._json(200, workbench.state())
        elif path == "/api/cvr-trend-details":
            self._json(200, workbench.cvr_trend_details())
        elif match := VISION_DEBUG_PATH.fullmatch(path):
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                self._json(403, {"error": "请从本工作台查看调试记录。"})
                return
            try:
                record = workbench.read_vision_debug(match[1], match[3])
            except LookupError as exc:
                self._json(404, {"error": str(exc)})
                return
            if match[3]:
                body, mime = record
                self._reply(200, body, mime)
            else:
                download = parse_qs(url.query).get("download") == ["1"]
                self._reply(200, record, "application/json; charset=utf-8",
                            attachment=f"{match[1]}-llm-debug.json" if download else None)
        elif match := DEBUG_PATH.fullmatch(path):
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                self._json(403, {"error": "请从本工作台查看调试记录。"})
                return
            diagnosis_id = int(match[1])
            try:
                record = workbench.read_debug(diagnosis_id)
            except LookupError as exc:
                self._json(404, {"error": str(exc)})
                return
            download = parse_qs(url.query).get("download") == ["1"]
            self._reply(200, record, "application/json; charset=utf-8",
                        attachment=f"diagnosis-{diagnosis_id}-llm-debug.json" if download else None)
        elif path in ASSETS:
            filename, content_type = ASSETS[path]
            self._reply(200, (STATIC_ROOT / filename).read_bytes(), content_type)
        elif match := REFERENCE_IMAGE_PATH.fullmatch(path):
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                self._json(403, {"error": "请从本工作台查看商品参考图。"})
                return
            if match[1] in workbench.catalog:
                try:
                    photo = (REFERENCE_IMAGE_ROOT / f"{match[1]}.jpg").read_bytes()
                except OSError:
                    pass
                else:
                    self._reply(200, photo, "image/jpeg")
                    return
            self._json(404, {"error": "没有可用的商品参考图。"})
        elif path.startswith("/vision-assets/") and getattr(workbench, "vision", None):
            image = asset_path(path.removeprefix("/vision-assets/"))
            if image is not None and image.is_file():
                self._reply(200, image.read_bytes(), "image/png")
            else:
                self._json(404, {"error": "未找到模拟主图。"})
        elif path == "/favicon.ico":
            self._reply(204, b"", "image/x-icon")
        else:
            self._json(404, {"error": "未找到请求的资源。"})

    def _read_payload(self, maximum=16000):
        size = int(self.headers.get("Content-Length", "0"))
        if size <= 0 or size > maximum or self.headers.get_content_type() != "application/json":
            raise ValueError("请求须为 JSON 对象，且不得超过 16 KB。" if maximum == 16000
                             else "上传须为 JSON，每张 PNG/JPEG 图片不得超过 2 MiB。")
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
            if path == "/api/vision/compare":
                body = self._read_payload(MAX_UPLOAD_JSON_BYTES)
                if set(body) - {"historical", "current"}:
                    raise ValueError("仅支持上传历史主图和当前主图。")
                self._json(200, workbench.compare_main_images(body.get("historical"), body.get("current")))
                return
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


def main(*, on_ready=None):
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
        llm_debug = load_debug_flag()
        vision, vision_error = load_vision()
        if vision_error:
            raise ValueError(vision_error)
        db = args.db.resolve()
        with database_lock(db):
            workbench = Workbench(db, model, model_error, seed=args.seed, initial_cycle=args.initial_cycle,
                                  llm_debug=llm_debug, vision=vision)
            with WorkbenchServer(args.port, workbench) as server:
                print(f"模拟经营工作台 http://127.0.0.1:{server.server_port}  [{workbench.model_mode}]", flush=True)
                workbench.submit("monitor")
                if on_ready is not None:
                    on_ready(server)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
    except (ValueError, OSError) as exc:
        parser.exit(1, f"服务启动失败：{exc}\n")


if __name__ == "__main__":
    main()
