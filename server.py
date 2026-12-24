"""ローカル専用のWebサーバー。起動: python server.py"""
import http.client
import json
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import files
import store

HOST = "127.0.0.1"
PORT = 8765
APP = {"app": "WorkNote"}
INDEX = Path(__file__).resolve().parent / "web" / "index.html"
LOCK = threading.Lock()
STORES = {"/api/tasks": store, "/api/files": files}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not self._local_request():
            return
        if self.path == "/":
            self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/tasks":
            self._run(store.view)
        elif self.path == "/api/files":
            self._run(files.load)
        elif self.path == "/api/export.csv":
            self._run(store.to_csv, lambda body: self._send(200, body, "text/csv; charset=utf-8"))
        elif self.path == "/api/ping":
            self._json(200, APP)
        else:
            self._json(404, {"error": "見つかりません"})

    def do_POST(self):
        self._read_body()
        if not self._local_request():
            return
        if self.path == "/api/quit":
            self._quit()
            return
        if self.path == "/api/files":
            self._run(lambda: files.add(self._body()))
            return
        if self.path != "/api/tasks":
            self._json(404, {"error": "見つかりません"})
            return

        def add():
            body = self._body()
            return store.add(body.get("title"), body.get("due"), body.get("memo", ""),
                             body.get("start"), body.get("parent"), body.get("estimate"))

        self._run(add)

    def do_PATCH(self):
        self._read_body()
        if not self._local_request():
            return
        target, item_id = self._target()
        if target:
            self._run(lambda: target.update(item_id, self._body()))

    def do_DELETE(self):
        self._read_body()
        if not self._local_request():
            return
        target, item_id = self._target()
        if target:
            self._run(lambda: target.delete(item_id))

    def _target(self):
        """/api/tasks/1 のようなパスから、扱うモジュールと id を返す。"""
        prefix, _, item_id = self.path.rpartition("/")
        if prefix in STORES and item_id.isdecimal():
            return STORES[prefix], int(item_id)
        self._json(404, {"error": "見つかりません"})
        return None, None

    def _quit(self):
        self._json(200, {"ok": True})
        # 保存中なら終わるのを待ってから止める
        with LOCK:
            self.server.shutdown()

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

    def _run(self, action, respond=None):
        try:
            with LOCK:
                result = action()
        except KeyError:
            self._json(404, {"error": "対象のデータがありません"})
        except (ValueError, OSError) as e:
            self._json(400, {"error": str(e)})
        else:
            if respond:
                respond(result)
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


def log_to_file():
    """pythonw には標準出力がなく、そのままではログ出力で落ちるためファイルに書く。"""
    path = store.DATA_FILE.with_name("app.log")
    path.parent.mkdir(exist_ok=True)
    sys.stdout = sys.stderr = open(path, "a", encoding="utf-8", buffering=1)


def already_running(port):
    """そのポートで動いているのが、このアプリかどうか。"""
    conn = http.client.HTTPConnection(HOST, port, timeout=3)
    try:
        conn.request("GET", "/api/ping")
        return json.loads(conn.getresponse().read()) == APP
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def main(port=PORT, open_browser=False):
    if sys.stderr is None:
        log_to_file()
    url = f"http://{HOST}:{port}"
    try:
        server = Server((HOST, port), Handler)
    except OSError as e:
        if not already_running(port):
            print(f"起動できません。ポート {port} を別のアプリが使っている可能性があります: {e}",
                  file=sys.stderr)
            return 1
        print(f"すでに起動しています: {url}")
        if open_browser:
            webbrowser.open(url)
        return 0
    with server:
        print(f"{url} を開いてください(終了は画面の「終了」か Ctrl+C)")
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main(open_browser="--open" in sys.argv))
