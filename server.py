"""ローカル専用のWebサーバー。起動: python server.py"""
import json
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import store

HOST = "127.0.0.1"
PORT = 8765
INDEX = Path(__file__).resolve().parent / "web" / "index.html"
LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not self._local_request():
            return
        if self.path == "/":
            self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/tasks":
            self._run(store.load)
        else:
            self._json(404, {"error": "見つかりません"})

    def do_POST(self):
        self._read_body()
        if not self._local_request():
            return
        if self.path != "/api/tasks":
            self._json(404, {"error": "見つかりません"})
            return

        def add():
            body = self._body()
            return store.add(body.get("title"), body.get("due"), body.get("memo", ""))

        self._run(add)

    def do_PATCH(self):
        self._read_body()
        if not self._local_request():
            return
        prefix, _, task_id = self.path.rpartition("/")
        if prefix != "/api/tasks" or not task_id.isdecimal():
            self._json(404, {"error": "見つかりません"})
            return
        self._run(lambda: store.update(int(task_id), self._body()))

    def _local_request(self):
        """他サイトのページ経由でのアクセスを拒否する。"""
        port = self.server.server_address[1]
        hosts = (f"{HOST}:{port}", f"localhost:{port}")
        origin = self.headers.get("Origin")
        if self.headers.get("Host") in hosts and (
            origin is None or origin in [f"http://{h}" for h in hosts]
        ):
            return True
        self._json(403, {"error": "許可されていないアクセスです"})
        return False

    def _read_body(self):
        """拒否する場合も先に読み切る。読まずに返すとWindowsで接続が切れる。"""
        length = self.headers.get("Content-Length", "")
        self.raw = self.rfile.read(int(length)) if length.isdecimal() else b""

    def _body(self):
        if self.headers.get_content_type() != "application/json":
            raise ValueError("JSONで送ってください")
        body = json.loads(self.raw)
        if not isinstance(body, dict):
            raise ValueError("JSONオブジェクトで送ってください")
        return body

    def _run(self, action):
        try:
            with LOCK:
                result = action()
        except KeyError:
            self._json(404, {"error": "タスクがありません"})
        except (ValueError, OSError) as e:
            self._json(400, {"error": str(e)})
        else:
            self._json(200, result)

    def _json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send(code, body, "application/json; charset=utf-8")

    def _send(self, code, body, content_type):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


class Server(ThreadingHTTPServer):
    # Windowsで二重起動が黙って成功しないようにする
    allow_reuse_address = False


if __name__ == "__main__":
    with Server((HOST, PORT), Handler) as server:
        print(f"http://{HOST}:{PORT} を開いてください(終了は Ctrl+C)")
        if "--open" in sys.argv:
            webbrowser.open(f"http://{HOST}:{PORT}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
